"""学習による順位付け（LTR）の候補と特徴を作る（docs/ltr.md）。

評価期間の訪問済み除外の行（正解が履歴にない行）ごとに、複数の手がかりの上位を合わせて候補を作り、
候補ごとの特徴を計算する。予測時刻より前の行だけを使う（同行者・直近の訪問なども同じ）。
"""

import time

import numpy as np
import pandas as pd
import scipy.sparse as sp

from src.evaluation.evaluate import make_states
from src.models.geomf.model import GeoMFRecommender

# 経度・緯度を km にする係数（ニューヨークの緯度 40.7 度）
KX = 111.0 * np.cos(np.radians(40.7))
KY = 111.0
COMP_WINDOWS = [0.5, 1, 3, 6, 24, 24 * 30, 24 * 365 * 10]  # 同行者の訪問を数える時間（時間）


def companion_pairs(every, hours=1):
    """同じ地点に hours 時間以内にチェックインした別のユーザーの組（両方向、組ができた時刻）。"""
    pairs = []
    for _, g in every.groupby("placeid"):
        if len(g) < 2:
            continue
        tg = g["datetime"].to_numpy()
        ug = g["userid"].to_numpy()
        for i in range(len(g)):
            j = i + 1
            while j < len(g) and tg[j] - tg[i] <= np.timedelta64(hours, "h"):
                if ug[j] != ug[i]:
                    pairs.append((ug[i], ug[j], tg[j]))
                    pairs.append((ug[j], ug[i], tg[j]))
                j += 1
    return pd.DataFrame(pairs, columns=["u", "v", "t"]).sort_values("t", kind="stable")


def to_float32(df):
    """メモリを減らすため、特徴を float32 にする。"""
    feats = [c for c in df.columns if c not in ("sid", "userid", "cand", "label")]
    return df.astype({c: np.float32 for c in feats})


def build(train, period, places, geomf_params, seed, pool_size, name):
    """period の訪問済み除外の行ごとに候補と特徴を作る。

    places は placeid を索引にした地点の表。pool_size は手がかりごとに候補に加える件数
    """
    t0 = time.perf_counter()
    items = pd.Index(sorted(train["placeid"].unique()))
    n = len(items)
    ip = places.loc[items]
    X = ip["lng"].to_numpy() * KX
    Y = ip["lat"].to_numpy() * KY
    cat_codes, _ = pd.factorize(ip["category"])
    n_cat = cat_codes.max() + 1
    train_idx = items.get_indexer(train["placeid"])
    pop = np.bincount(train_idx, minlength=n).astype(float)
    lp = np.log1p(pop)

    # 時間帯（4 時間ごと）× 地点の割合、× カテゴリの上振れ
    hb = train["datetime"].dt.hour.to_numpy() // 4
    hour_pop = np.zeros((6, n))
    np.add.at(hour_pop, (hb, train_idx), 1)
    hour_share = (hour_pop + 1) / (pop + 6)
    cat_hour = np.zeros((6, n_cat))
    np.add.at(cat_hour, (hb, cat_codes[train_idx]), 1)
    cat_hour = (cat_hour + 1) / (cat_hour.sum(1, keepdims=True) + n_cat)
    cat_all = np.bincount(cat_codes[train_idx], minlength=n_cat) + 1
    cat_lift = np.log(cat_hour / (cat_all / cat_all.sum()))
    # 時刻（24 区分）と曜日 × 時刻（168 区分）ごとの地点の訪問数（開いていそうな時刻の手がかり）
    h24 = train["datetime"].dt.hour.to_numpy()
    how = train["datetime"].dt.day_of_week.to_numpy() * 24 + h24
    pop_h24 = np.zeros((24, n))
    np.add.at(pop_h24, (h24, train_idx), 1)
    pop_how = np.zeros((168, n))
    np.add.at(pop_how, (how, train_idx), 1)
    # カテゴリ × 時刻、地点 × 曜日、地点の時刻の分布（前後 1 時間でならす）
    cat_h24 = np.zeros((24, n_cat))
    np.add.at(cat_h24, (h24, cat_codes[train_idx]), 1)
    pop_dow = np.zeros((7, n))
    np.add.at(pop_dow, (train["datetime"].dt.day_of_week.to_numpy(), train_idx), 1)
    smooth = pop_h24 + np.roll(pop_h24, 1, 0) + np.roll(pop_h24, -1, 0) + 0.1
    place_prof = smooth / np.linalg.norm(smooth, axis=0, keepdims=True)

    # 遷移（同じユーザーの連続した 2 行）
    tr = train.sort_values(["userid", "datetime"], kind="stable")
    a = items.get_indexer(tr["placeid"])
    same = tr["userid"].to_numpy()[1:] == tr["userid"].to_numpy()[:-1]
    T = sp.csr_matrix((np.ones(same.sum()), (a[:-1][same], a[1:][same])), shape=(n, n))
    T.sum_duplicates()
    t_out = np.asarray(T.sum(1)).ravel()
    # 初訪問への遷移（A の次に B へ初めて行った。同じユーザーは 1 票）
    first = ~tr.duplicated(["userid", "placeid"]).to_numpy()
    fmask = same & first[1:]
    fp = pd.DataFrame(
        {"u": tr["userid"].to_numpy()[1:][fmask], "a": a[:-1][fmask], "b": a[1:][fmask]}
    ).drop_duplicates()
    F = sp.csr_matrix((np.ones(len(fp)), (fp["a"], fp["b"])), shape=(n, n))
    F.sum_duplicates()
    f_out = np.asarray(F.sum(1)).ravel()
    # セル（1 km）からの遷移
    cell = np.floor(X).astype(np.int64) * 100003 + np.floor(Y).astype(np.int64)
    cell_codes, cell_idx = np.unique(cell, return_inverse=True)
    C = sp.csr_matrix(
        (np.ones(same.sum()), (cell_idx[a[:-1][same]], a[1:][same])), shape=(len(cell_codes), n)
    )
    C.sum_duplicates()
    c_out = np.asarray(C.sum(1)).ravel()

    # アイテム類似度（コサイン）とユーザー間の協調フィルタリング（上位 50 人）
    uidx = pd.Index(sorted(train["userid"].unique()))
    B = sp.csr_matrix(
        (np.ones(len(train)), (uidx.get_indexer(train["userid"]), train_idx)), shape=(len(uidx), n)
    )
    B.sum_duplicates()
    B.data[:] = 1
    co = (B.T @ B).tocsr().astype(np.float32)
    co.setdiag(0)
    co.eliminate_zeros()
    deg = np.asarray(B.sum(0)).ravel()
    norm = sp.diags(1 / np.sqrt(np.maximum(deg, 1)))
    cos = (norm @ co @ norm).tocsr()
    # RP3β: 地点 → ユーザー → 地点の遷移確率を、行き先の訪問者数の β 乗で割る
    # （人気の地点を経由しにくくする）
    P_ui = sp.diags(1 / np.maximum(np.asarray(B.sum(1)).ravel(), 1)) @ B
    P_iu = sp.diags(1 / np.maximum(np.asarray(B.sum(0)).ravel(), 1)) @ B.T
    rp3 = (P_iu @ P_ui).tocsr() @ sp.diags(1 / np.maximum(np.asarray(B.sum(0)).ravel(), 1) ** 0.5)
    rp3 = rp3.tocsr()
    rp3.setdiag(0)
    rp3.eliminate_zeros()
    visitors = np.log1p(deg)
    Bn = sp.diags(1 / np.sqrt(np.maximum(np.asarray(B.sum(1)).ravel(), 1))) @ B
    U = (Bn @ Bn.T).toarray().astype(np.float32)
    np.fill_diagonal(U, 0)
    nb = np.argpartition(-U, 50, axis=1)[:, :50]
    W = np.zeros_like(U)
    np.put_along_axis(W, nb, np.take_along_axis(U, nb, 1), 1)
    ucf = np.asarray((sp.csr_matrix(W) @ B).todense(), dtype=np.float32)
    nb_w = np.take_along_axis(U, nb, 1)  # 似たユーザー上位 50 人との類似度
    # 似たユーザー上位 200 人（類似度を重みにする）
    nb200 = np.argpartition(-U, 200, axis=1)[:, :200]
    W200 = np.zeros_like(U)
    np.put_along_axis(W200, nb200, np.take_along_axis(U, nb200, 1), 1)
    del U, W
    # 共通の訪問地点の数（2 以上だけ。数を重みにする）
    common = (B @ B.T).toarray().astype(np.float32)
    np.fill_diagonal(common, 0)
    common[common < 2] = 0

    # GeoMF（カテゴリなし・あり）
    G = {}
    for c in [False, True]:
        m = GeoMFRecommender({**geomf_params, "use_category": c}, seed)
        m.fit(train, places.reset_index())
        G[c] = (m.P @ m.Q.T + (m.features @ m.X.T).T).astype(np.float32)
        gusers = m.users
    print(f"[{name}] GeoMF 学習 {time.perf_counter() - t0:.0f} 秒", flush=True)

    # 全ユーザーの流れ（予測時刻より前の行だけを使う）
    every = pd.concat([train, period[["userid", "placeid", "datetime"]]])
    every = every.sort_values("datetime", kind="stable")
    allrows = every[every["placeid"].isin(items)]
    times = allrows["datetime"].to_numpy()
    pidx = items.get_indexer(allrows["placeid"])
    first_seen = train.groupby("placeid")["datetime"].min().reindex(items).to_numpy()

    pairs = companion_pairs(every)
    comp_by_user = {u: g for u, g in pairs.groupby("u")}
    # ゆるい同行者（同じ地点に 6 時間以内）
    loose = companion_pairs(every, hours=6)
    loose_by_user = {u: g for u, g in loose.groupby("u")}
    # 同行者の同行者（学習期間の中で 1 時間以内に同じ地点。時刻は見ない）
    tp = companion_pairs(train)[["u", "v"]].drop_duplicates()
    tp = tp[tp["u"].isin(uidx) & tp["v"].isin(uidx)]
    A = sp.csr_matrix(
        (np.ones(len(tp)), (uidx.get_indexer(tp["u"]), uidx.get_indexer(tp["v"]))),
        shape=(len(uidx), len(uidx)),
    )
    hop2 = ((A @ A) + A).tocsr()
    hop2.setdiag(0)
    hop2.eliminate_zeros()
    hop2.data[:] = 1
    all_ui = uidx.get_indexer(allrows["userid"])  # 訓練データにいないユーザーは -1

    # 地区（1 km セル）× カテゴリの初訪問の数（学習期間の全体）
    fv_idx = a[first]
    fv_key = cell_idx[fv_idx] * n_cat + cat_codes[fv_idx]
    keys, counts = np.unique(fv_key, return_counts=True)
    item_key = cell_idx * n_cat + cat_codes
    pos = np.searchsorted(keys, item_key)
    pos = np.minimum(pos, len(keys) - 1)
    fv_cell_cat = np.where(keys[pos] == item_key, counts[pos], 0)
    n_cells = len(cell_codes)

    # 初訪問への遷移を、粗いセルから細かいセルまで（遷移元のセル → 行き先のセル）
    def cell_of(km):
        c = np.floor(X / km).astype(np.int64) * 100003 + np.floor(Y / km).astype(np.int64)
        return np.unique(c, return_inverse=True)[1]

    multi_cell = []
    for km in (0.5, 3.0):
        ci = cell_of(km)
        m = ci.max() + 1
        M = sp.csr_matrix((np.ones(len(fp)), (ci[fp["a"]], ci[fp["b"]])), shape=(m, m))
        M.sum_duplicates()
        out_m = np.maximum(np.asarray(M.sum(1)).ravel(), 1)
        size = np.bincount(ci, minlength=m)  # セルの中の地点の数
        multi_cell.append((ci, M, out_m, size))
    # 初訪問の行き先カテゴリ（直前のカテゴリ → 次のカテゴリ、1 票ずつ）
    CC = np.zeros((n_cat, n_cat))
    np.add.at(CC, (cat_codes[fp["a"]], cat_codes[fp["b"]]), 1)
    CC = (CC + 1) / (CC.sum(1, keepdims=True) + n_cat)
    # 0.7 km 以内の地点どうしの近さ（同行者が行った場所の周辺に広げる）
    K = sp.lil_matrix((n, n), dtype=np.float32)
    for i in range(n):
        d = np.hypot(X - X[i], Y - Y[i])
        j = np.nonzero(d < 0.7)[0]
        K[i, j] = np.exp(-d[j] / 0.3)
    K = K.tocsr()
    K.setdiag(0)
    K.eliminate_zeros()

    # 直近の遷移: 全ユーザーの連続した 2 行（予測時刻より前に 2 行目がある）を遷移元ごとに
    ar = allrows.sort_values(["userid", "datetime"], kind="stable")
    ar_p = items.get_indexer(ar["placeid"])
    ar_same = ar["userid"].to_numpy()[1:] == ar["userid"].to_numpy()[:-1]
    rtp = pd.DataFrame(
        {
            "a": ar_p[:-1][ar_same],
            "b": ar_p[1:][ar_same],
            "t": ar["datetime"].to_numpy()[1:][ar_same],
        }
    ).sort_values("t", kind="stable")
    rt_by_a = {k: (g["t"].to_numpy(), g["b"].to_numpy()) for k, g in rtp.groupby("a")}

    def recent_trans(last_idx, when, days):
        out = np.zeros(n)
        r = rt_by_a.get(last_idx)
        if r is None:
            return out
        lo = np.searchsorted(r[0], np.datetime64(when - pd.Timedelta(days=days)))
        hi_ = np.searchsorted(r[0], np.datetime64(when))
        if hi_ > lo:
            np.add.at(out, r[1][lo:hi_], 1.0)
        return out

    def social_recent(weights, lo_t, hi):
        """全員の [lo_t, 予測時刻) の訪問を、ユーザーごとの weights で重み付けして足す。"""
        lo = np.searchsorted(times, lo_t)
        ui = all_ui[lo:hi]
        w = np.where(ui >= 0, weights[np.maximum(ui, 0)], 0)
        return np.bincount(pidx[lo:hi], weights=w, minlength=n)

    rows_by_user = {
        u: (g["datetime"].to_numpy(), items.get_indexer(g["placeid"]))
        for u, g in allrows.groupby("userid")
    }

    by_place = {
        pid: (g["datetime"].to_numpy(), g["userid"].to_numpy())
        for pid, g in every.groupby("placeid")
    }

    def now_companion(userid, last_place, last_time, when):
        """直前の地点に前後 1 時間以内にいた別のユーザーの、その後（予測時刻より前）の訪問。"""
        out = np.zeros(n)
        tg, ug = by_place[last_place]
        end_t = np.datetime64(when)
        lo = np.searchsorted(tg, np.datetime64(last_time - pd.Timedelta(hours=1)))
        hi = np.searchsorted(tg, min(np.datetime64(last_time + pd.Timedelta(hours=1)), end_t))
        others = set(ug[lo:hi].tolist()) - {userid}
        start = np.datetime64(last_time - pd.Timedelta(hours=1))
        for v in others:
            r = rows_by_user.get(v)
            if r is None:
                continue
            a_, b_ = np.searchsorted(r[0], start), np.searchsorted(r[0], end_t)
            if b_ > a_:
                np.add.at(out, r[1][a_:b_], 1.0)
        return out, len(others)

    def recent_visits(users, weights, when):
        """users の直近 3 時間・24 時間の訪問を weights で重み付けして数える。"""
        out = np.zeros((2, n))
        end_t = np.datetime64(when)
        lo3 = np.datetime64(when - pd.Timedelta(hours=3))
        lo24 = np.datetime64(when - pd.Timedelta(hours=24))
        for v, w in zip(users, weights, strict=True):
            r = rows_by_user.get(v)
            if r is None:
                continue
            b = np.searchsorted(r[0], end_t)
            a24 = np.searchsorted(r[0], lo24)
            if b > a24:
                np.add.at(out[1], r[1][a24:b], w)
                a3 = np.searchsorted(r[0], lo3)
                if b > a3:
                    np.add.at(out[0], r[1][a3:b], w)
        return out

    def companion(userid, when):
        """同行者の訪問。重みは組の数。加えて、会った別々の日の数で重み付けした 3 時間・24 時間の
        合計と最大（最も強い同行者の寄与）を返す。"""
        out = np.zeros((len(COMP_WINDOWS), n))
        days_sum = np.zeros((2, n))
        days_max = np.zeros((2, n))
        g = comp_by_user.get(userid)
        if g is None:
            return out, 0, days_sum, days_max
        end_t = np.datetime64(when)
        g = g[g["t"] < end_t]
        vc = g["v"].value_counts()
        n_days = g.assign(day=g["t"].dt.floor("D")).groupby("v")["day"].nunique()
        for v, w in vc.items():
            r = rows_by_user.get(v)
            if r is None:
                continue
            b = np.searchsorted(r[0], end_t)
            wd = np.log1p(n_days[v])
            for k, hours in enumerate(COMP_WINDOWS):
                lo = np.searchsorted(r[0], np.datetime64(when - pd.Timedelta(hours=hours)))
                if b > lo:
                    np.add.at(out[k], r[1][lo:b], np.log1p(w))
                    if hours in (3, 24):
                        j = 0 if hours == 3 else 1
                        np.add.at(days_sum[j], r[1][lo:b], wd)
                        np.maximum.at(days_max[j], r[1][lo:b], wd)
        return out, len(vc), days_sum, days_max

    states = make_states(train, period)
    rows = []
    n_states = 0
    for sid, (s, target) in enumerate(states):
        h = s.history
        if h["placeid"].eq(target).any():
            continue
        n_states += 1
        hidx = items.get_indexer(h["placeid"])
        seen = np.unique(hidx)
        last = hidx[-1]
        prev = hidx[-2] if len(hidx) > 1 else last
        age = (s.datetime - h["datetime"]).dt.total_seconds().to_numpy() / 86400
        tnow = np.datetime64(s.datetime)
        hi = np.searchsorted(times, tnow)
        lo1 = np.searchsorted(times, np.datetime64(s.datetime - pd.Timedelta(days=1)))
        lo7 = np.searchsorted(times, np.datetime64(s.datetime - pd.Timedelta(days=7)))
        rt1 = np.log1p(np.bincount(pidx[lo1:hi], minlength=n))
        rt7 = np.log1p(np.bincount(pidx[lo7:hi], minlength=n))
        # 全員の直近の訪問（30 分〜6 時間）と、最後に誰かが訪れてからの時間（24 時間まで）
        buzz = {}
        for hrs in (0.5, 1, 3, 6):
            lo_b = np.searchsorted(times, np.datetime64(s.datetime - pd.Timedelta(hours=hrs)))
            buzz[hrs] = np.bincount(pidx[lo_b:hi], minlength=n)
        lo24b = np.searchsorted(times, np.datetime64(s.datetime - pd.Timedelta(hours=24)))
        last_age = np.full(n, 24.0)
        age_h = (tnow - times[lo24b:hi]) / np.timedelta64(1, "h")
        np.minimum.at(last_age, pidx[lo24b:hi], age_h)
        # 直近の訪問ほど重くした合計（15 分・1 時間・6 時間で減衰）、
        # 普段（直近 7 日の 6 時間あたり）との比、周り 0.7 km の直近 3 時間と 1 時間の減衰、
        # 同じカテゴリの直近 3 時間
        decay_q = np.bincount(pidx[lo24b:hi], weights=np.exp(-age_h * 4), minlength=n)
        decay1 = np.bincount(pidx[lo24b:hi], weights=np.exp(-age_h), minlength=n)
        decay6 = np.bincount(pidx[lo24b:hi], weights=np.exp(-age_h / 6), minlength=n)
        week = np.bincount(pidx[lo7:hi], minlength=n)
        trend = np.log((buzz[6] + 1) / (week / 28 + 1))
        area3 = K @ buzz[3].astype(float)
        area_d1 = K @ decay1
        cat3 = np.bincount(cat_codes, weights=buzz[3], minlength=n_cat)[cat_codes]
        # 直前の地点からの、直近 6 時間・24 時間の全員の移動先
        rtr6h = recent_trans(last, s.datetime, 0.25)
        rtr24h = recent_trans(last, s.datetime, 1)
        d_last = np.hypot(X - X[last], Y - Y[last])
        d_prev = np.hypot(X - X[prev], Y - Y[prev])
        d_center = np.hypot(X - np.median(X[hidx]), Y - np.median(Y[hidx]))
        recent = np.unique(hidx[-50:])
        d_min = np.min(np.hypot(X[:, None] - X[recent][None], Y[:, None] - Y[recent][None]), axis=1)
        trans = T[last].toarray().ravel()
        ftrans = F[last].toarray().ravel()
        fhist = np.asarray(F[hidx[-10:]].sum(0)).ravel()
        ctrans = C[cell_idx[last]].toarray().ravel()
        v = sp.csr_matrix((np.exp(-age / 30), (np.zeros(len(hidx), int), hidx)), shape=(1, n))
        knn = (v @ cos).toarray().ravel()
        knn_last = cos[last].toarray().ravel()
        # 履歴から 1 歩と 2 歩（1 歩目の上位 200 地点から、もう 1 歩）
        rw1 = (v @ rp3).toarray().ravel()
        top1 = np.argpartition(-rw1, 200)[:200]
        rw2 = (
            (sp.csr_matrix((rw1[top1], (np.zeros(200, int), top1)), shape=(1, n)) @ rp3)
            .toarray()
            .ravel()
        )
        cat_hist = np.bincount(cat_codes[hidx], minlength=n_cat)
        cat_pref = (cat_hist[cat_codes] + 1) / (len(hidx) + n_cat)
        hour = s.datetime.hour // 4
        # 予測時刻の前後 1 時間の訪問数（時刻・曜日 × 時刻）、カテゴリの時刻の上振れ、
        # 本人と地点の時刻の分布の近さ、曜日の割合
        hh = s.datetime.hour
        hrs3 = [(hh - 1) % 24, hh, (hh + 1) % 24]
        near_h = pop_h24[hrs3].sum(0)
        wh = s.datetime.day_of_week * 24 + hh
        near_how = pop_how[[(wh - 1) % 168, wh, (wh + 1) % 168]].sum(0)
        cat_now = (cat_h24[hrs3].sum(0) + 1) / (cat_h24.sum(0) + 8)
        all_now = cat_h24[hrs3].sum() / cat_h24.sum()
        u_h = np.bincount(h["datetime"].dt.hour.to_numpy(), minlength=24).astype(float)
        u_h = u_h + np.roll(u_h, 1) + np.roll(u_h, -1) + 0.1
        time_fit = (u_h / np.linalg.norm(u_h)) @ place_prof
        dow_share = (pop_dow[s.datetime.day_of_week] + 1 / 7) / (pop + 1)
        g0 = G[False][gusers.get_loc(s.userid)]
        g1 = G[True][gusers.get_loc(s.userid)]
        uc = ucf[uidx.get_loc(s.userid)]
        newness = (tnow - first_seen) / np.timedelta64(1, "D")
        # 本人がよくいる地区（同じ平日・休日 × 4 時間帯と、全体）
        hdt = h["datetime"]
        h_ctx = (hdt.dt.day_of_week.to_numpy() >= 5) * 6 + hdt.dt.hour.to_numpy() // 4
        now_ctx = (s.datetime.weekday() >= 5) * 6 + s.datetime.hour // 4
        h_cell = cell_idx[hidx]
        u_cell_all = np.bincount(h_cell, minlength=n_cells)[cell_idx]
        u_cell_ctx = np.bincount(h_cell[h_ctx == now_ctx], minlength=n_cells)[cell_idx]
        rtr7 = recent_trans(last, s.datetime, 7)
        rtr30 = recent_trans(last, s.datetime, 30)
        comp, n_comp, cdays, cmax = companion(s.userid, s.datetime)
        row_u = uidx.get_loc(s.userid)
        lo3_t = np.datetime64(s.datetime - pd.Timedelta(hours=3))
        lo24_t = np.datetime64(s.datetime - pd.Timedelta(hours=24))
        w_common = np.log1p(common[row_u])
        w_200 = W200[row_u]
        w_hop2 = hop2[row_u].toarray().ravel()
        soc = {}
        for key, w in [("common", w_common), ("nb200", w_200), ("hop2", w_hop2)]:
            soc[key + "3h"] = social_recent(w, lo3_t, hi)
            soc[key + "24h"] = social_recent(w, lo24_t, hi)
        nbr = recent_visits(uidx[nb[row_u]], nb_w[row_u], s.datetime)
        # 同行者・似たユーザーが直近に行った場所の周辺
        near_c3 = K @ comp[2]
        near_c24 = K @ comp[4]
        near_nb24 = K @ nbr[1]
        # 粗いセル・細かいセルへの初訪問の遷移の割合（セルの中の地点の数で割る）
        mc = []
        for ci, M, out_m, size in multi_cell:
            row = M[ci[last]].toarray().ravel()
            mc.append(row[ci] / out_m[ci[last]] / size[ci])
        ncat = CC[cat_codes[last]][cat_codes]
        lg = loose_by_user.get(s.userid)
        if lg is None:
            lrec = np.zeros((2, n))
        else:
            lvc = lg[lg["t"] < tnow]["v"].value_counts()
            lrec = recent_visits(lvc.index, np.log1p(lvc.to_numpy()), s.datetime)
        nowc, n_now = now_companion(
            s.userid, h["placeid"].iloc[-1], h["datetime"].iloc[-1], s.datetime
        )

        sources = [
            g0,
            g1,
            -d_last + 1e-3 * lp,
            np.log1p(trans) + 1e-3 * lp,
            rt1 + 1e-3 * lp,
            knn + 1e-6 * lp,
            lp,
            uc + 1e-6 * lp,
            np.log1p(ctrans) + 1e-3 * lp,
            np.log1p(fhist) + 1e-3 * lp,
            comp[2] + 1e-3 * lp,
            comp[5] + 1e-3 * lp,
            nowc + 1e-3 * lp,
            nbr[1] + 1e-3 * lp,
            lrec[1] + 1e-3 * lp,
            soc["common24h"] + 1e-3 * lp,
            soc["nb20024h"] + 1e-3 * lp,
            soc["hop224h"] + 1e-3 * lp,
            rtr7 + 1e-3 * lp,
            np.log1p(u_cell_ctx) + 0.1 * np.log1p(fv_cell_cat) + 1e-3 * lp,
            rw1 + 1e-9 * lp,
            rw2 + 1e-9 * lp,
            near_c24 + 1e-3 * lp,
            mc[0] + 1e-3 * lp,
            buzz[3] + 1e-3 * lp,
            buzz[3] * np.exp(-d_last / 2) + 1e-3 * lp,
            decay1 + 1e-3 * lp,
            area3 * np.exp(-d_last / 2) + 1e-3 * lp,
            rtr24h + 1e-3 * lp,
            decay1 * np.exp(-d_last) + 1e-3 * lp,
        ]
        pool = set()
        for sc in sources:
            sc = sc.copy()
            sc[seen] = -np.inf
            pool.update(np.argpartition(-sc, pool_size)[:pool_size].tolist())
        pool = np.fromiter(pool, int)
        g0m = g0.copy()
        g0m[seen] = -np.inf
        g0_rank = (-g0m).argsort().argsort()
        rows.append(
            to_float32(
                pd.DataFrame(
                    {
                        "sid": sid,
                        "userid": s.userid,
                        "cand": pool,
                        "label": pool == items.get_loc(target),
                        "g0": g0[pool],
                        "g1": g1[pool],
                        "g0_rank": np.log1p(g0_rank[pool]),
                        "g0_z": (g0[pool] - g0.mean()) / (g0.std() + 1e-9),
                        "lp": lp[pool],
                        "vis": visitors[pool],
                        "rt1": rt1[pool],
                        "rt7": rt7[pool],
                        "d_last": np.log1p(d_last[pool]),
                        "d_prev": np.log1p(d_prev[pool]),
                        "d_center": np.log1p(d_center[pool]),
                        "d_min": np.log1p(d_min[pool]),
                        "trans": np.log1p(trans[pool]),
                        "trans_p": trans[pool] / max(t_out[last], 1),
                        "ftrans": np.log1p(ftrans[pool]),
                        "ftrans_p": ftrans[pool] / max(f_out[last], 1),
                        "fhist": np.log1p(fhist[pool]),
                        "ctrans": np.log1p(ctrans[pool]),
                        "ctrans_p": ctrans[pool] / max(c_out[cell_idx[last]], 1),
                        "knn": knn[pool],
                        "knn_last": knn_last[pool],
                        "ucf": uc[pool],
                        "rw1": rw1[pool] * 1e3,
                        "rw2": rw2[pool] * 1e3,
                        "near_c3": np.log1p(near_c3[pool]),
                        "near_c24": np.log1p(near_c24[pool]),
                        "near_nb24": np.log1p(near_nb24[pool]),
                        "mc05": mc[0][pool] * 1e3,
                        "mc3": mc[1][pool] * 1e3,
                        "ncat": ncat[pool],
                        **{f"buzz{h}h": np.log1p(v[pool]) for h, v in buzz.items()},
                        "last_age": last_age[pool],
                        "decay1": np.log1p(decay1[pool]),
                        "decay6": np.log1p(decay6[pool]),
                        "trend": trend[pool],
                        "area3": np.log1p(area3[pool]),
                        "cat3": np.log1p(cat3[pool]),
                        "area3_near": np.log1p(area3[pool]) * np.exp(-d_last[pool] / 2),
                        "decay_q": np.log1p(decay_q[pool]),
                        "area_d1": np.log1p(area_d1[pool]),
                        "rtr6h": np.log1p(rtr6h[pool]),
                        "rtr24h": np.log1p(rtr24h[pool]),
                        "decay1_near": np.log1p(decay1[pool]) * np.exp(-d_last[pool]),
                        "hour3": np.log1p(near_h[pool]),
                        "hour3_share": (near_h[pool] + 0.125) / (pop[pool] + 1),
                        "how3": np.log1p(near_how[pool]),
                        "how3_share": (near_how[pool] + 0.02) / (pop[pool] + 1),
                        "cat_now": np.log(cat_now[cat_codes[pool]] / all_now),
                        "time_fit": time_fit[pool],
                        "dow_share": dow_share[pool],
                        "buzz3h_near": np.log1p(buzz[3][pool]) * np.exp(-d_last[pool] / 2),
                        "buzz1h_near": np.log1p(buzz[1][pool]) * np.exp(-d_last[pool] / 2),
                        "cat_pref": cat_pref[pool],
                        "hshare": hour_share[hour][pool],
                        "clift": cat_lift[hour][cat_codes[pool]],
                        "newness": np.log1p(np.maximum(newness[pool], 0)),
                        "fv_cell_cat": np.log1p(fv_cell_cat[pool]),
                        "u_cell_all": np.log1p(u_cell_all[pool]),
                        "u_cell_ctx": np.log1p(u_cell_ctx[pool]),
                        "u_cell_ctx_share": u_cell_ctx[pool] / max((h_ctx == now_ctx).sum(), 1),
                        "rtr7": np.log1p(rtr7[pool]),
                        "rtr30": np.log1p(rtr30[pool]),
                        "comp30m": comp[0][pool],
                        "comp1h": comp[1][pool],
                        "comp3h": comp[2][pool],
                        "comp6h": comp[3][pool],
                        "comp24h": comp[4][pool],
                        "comp30d": comp[5][pool],
                        "comp_all": comp[6][pool],
                        "n_comp": np.log1p(n_comp),
                        "cdays3h": cdays[0][pool],
                        "cdays24h": cdays[1][pool],
                        "cmax3h": cmax[0][pool],
                        "cmax24h": cmax[1][pool],
                        "nb3h": nbr[0][pool],
                        "nb24h": nbr[1][pool],
                        **{f"soc_{k}": np.log1p(v[pool]) for k, v in soc.items()},
                        "loose3h": lrec[0][pool],
                        "loose24h": lrec[1][pool],
                        "now_comp": np.log1p(nowc[pool]),
                        "n_now": np.log1p(n_now),
                        "gap_h": np.log1p(age[-1] * 24),
                        "hist_len": np.log1p(len(hidx)),
                        "n_seen": np.log1p(len(seen)),
                    }
                )
            )
        )
    df = pd.concat(rows, ignore_index=True)
    del rows
    share = df.groupby("sid")["label"].any().sum() / n_states
    print(
        f"[{name}] 行 {n_states}・候補 {len(df)}・候補に正解がある割合 {share:.3f}・"
        f"{time.perf_counter() - t0:.0f} 秒",
        flush=True,
    )
    return df
