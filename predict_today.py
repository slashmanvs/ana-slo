import os
import sys
import json
from collections import defaultdict
from datetime import datetime, timedelta

MIN_GAMES = 3000
HIGH_SETTING = 5
LOOK_BACK_DAYS = 7
RB_THRESHOLD = 230.0  # RB確率の分母がこれ以下なら設定5相当

def load_folder(folder):
    data = {}
    for fname in sorted(os.listdir(folder)):
        if not fname.endswith('.txt'):
            continue
        date_str = fname.replace('.txt', '')
        filepath = os.path.join(folder, fname)
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        records = []
        for line in lines[1:]:
            cols = line.rstrip('\n').split('\t')
            if len(cols) < 10:
                continue
            try:
                games   = int(cols[2].replace(',', ''))
                diff    = int(cols[3].replace(',', '').replace('+', ''))
                rb_str  = cols[8]
                rb_prob = float(rb_str.split('/')[1]) if '/' in rb_str and rb_str != '1/0.0' else None
                setting = int(cols[-1])
            except:
                continue
            records.append({
                'unit': cols[1], 'model': cols[0],
                'games': games, 'diff': diff, 'rb_prob': rb_prob, 'setting': setting
            })
        data[date_str] = records
    return data

def next_date(date_str):
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    return (dt + timedelta(days=1)).strftime('%Y-%m-%d')

def prev_date(date_str):
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    return (dt - timedelta(days=1)).strftime('%Y-%m-%d')

def is_consecutive(d0, d1):
    try:
        return (datetime.strptime(d1, '%Y-%m-%d') - datetime.strptime(d0, '%Y-%m-%d')).days == 1
    except:
        return False

def predict(folder, analysis_path):
    with open(analysis_path, 'r', encoding='utf-8') as f:
        analysis = json.load(f)

    # ルールをmapに変換
    move_rule_map = defaultdict(list)
    for r in analysis['move_rules']:
        move_rule_map[r['from']].append((r['to'], r['rate'], r['cnt'], r['total']))

    rotation_rules = {(r['a'], r['b'], r['c']): r['cnt'] for r in analysis['rotation_rules']}
    block_rates    = {int(k): v['rate'] for k, v in analysis['block_rates'].items()}
    tail_rates     = {int(k): v['rate'] for k, v in analysis['tail_rates'].items()}
    avg_block      = sum(block_rates.values()) / len(block_rates) if block_rates else 0.1
    avg_tail       = sum(tail_rates.values())  / len(tail_rates)  if tail_rates  else 0.1
    stay_rate_map  = {r['unit']: r['rate'] for r in analysis['stay_rates']}

    # REB良し差枚悪しの翌日据え置き率マップ
    rb_good_map = {r['unit']: r for r in analysis.get('rb_good_diff_bad', [])}

    # 出しすぎ翌日の台別マップ
    overshot_map = {r['unit']: r for r in analysis.get('overshot_nextday', {}).get('unit_list', [])}
    hall_overshot_avg = analysis.get('overshot_nextday', {}).get('hall_avg_next_setting')

    # ホールデータ読み込み
    all_data = load_folder(folder)
    dates    = sorted(all_data.keys())
    latest   = dates[-1]
    today    = next_date(latest)

    print(f"分析ファイル: {analysis_path}")
    print(f"最新データ:   {latest}")
    print(f"予測対象日:   {today}\n")

    # 直近1週間
    week_dates = []
    d = latest
    for _ in range(LOOK_BACK_DAYS):
        if d in all_data:
            week_dates.append(d)
        d = prev_date(d)
    week_dates = sorted(week_dates)

    # 全台の機種マップ
    unit_model_map = {}
    for date in all_data:
        for d in all_data[date]:
            unit_model_map[d['unit']] = d['model']

    # =============================
    # 直近1週間の高設定台
    # =============================
    print("=" * 60)
    print("【直近1週間の高設定台】")
    print("=" * 60)
    for date in week_dates:
        highs = [d for d in all_data[date] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING]
        if highs:
            print(f"  {date}: " + ", ".join([f"台{d['unit']}({d['model'].replace('ジャグラー','J')})" for d in highs]))
        else:
            print(f"  {date}: 高設定台なし")

    # =============================
    # 昨日の出しすぎチェック
    # =============================
    yesterday_data = [d for d in all_data.get(latest, []) if d['games'] >= MIN_GAMES]
    big_winners_yesterday = [d for d in yesterday_data if d['diff'] >= 3000]
    hall_overshot_yesterday = len(big_winners_yesterday) >= 3

    if hall_overshot_yesterday and hall_overshot_avg is not None:
        print(f"\n  ⚠ 昨日({latest})はホール全体で出しすぎ({len(big_winners_yesterday)}台が+3000枚以上)")
        print(f"     過去の傾向: このような日の翌日平均設定は {hall_overshot_avg}")

    # =============================
    # スコア計算
    # =============================
    scores  = defaultdict(float)
    reasons = defaultdict(list)

    # 1. 翌日移動ルール
    for date in week_dates:
        nd = next_date(date)
        highs      = [d for d in all_data[date] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING]
        next_highs = {d['unit'] for d in all_data.get(nd, []) if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING}
        for h in highs:
            unit = h['unit']
            if unit not in next_highs:
                for to_unit, rate, cnt, total in move_rule_map[unit]:
                    scores[to_unit] += rate * 2
                    reasons[to_unit].append(f"台{unit}が{date}に落ちた → 移動先({rate*100:.0f}%, {cnt}/{total}回)")

    # 2. 据え置き期待（昨日高設定・据え置き率0%除外）
    for d in yesterday_data:
        if d['setting'] >= HIGH_SETTING:
            unit = d['unit']
            stay_rate = stay_rate_map.get(unit, None)
            if stay_rate is not None and stay_rate == 0.0:
                reasons[unit].append(f"昨日({latest})高設定だが据え置き率0%のため除外")
                continue
            # 出しすぎ台は据え置き期待を下げる
            if d['diff'] >= 3000 and unit in overshot_map:
                r = overshot_map[unit]
                if r['next_high_rate'] < 0.2:
                    scores[unit] += 0.3
                    reasons[unit].append(f"昨日({latest})高設定だが+3000枚超え・翌日高設定率{r['next_high_rate']*100:.0f}%のため減点")
                    continue
            scores[unit] += 1.0
            reasons[unit].append(f"昨日({latest})高設定（据え置き期待）")

    # 3. 2日連続
    if len(week_dates) >= 2:
        h1 = {d['unit'] for d in all_data[week_dates[-1]] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING}
        h2 = {d['unit'] for d in all_data[week_dates[-2]] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING}
        for unit in h1 & h2:
            scores[unit] += 1.5
            reasons[unit].append(f"2日連続({week_dates[-2]},{week_dates[-1]})高設定")

    # 4. ローテーション
    for i in range(len(week_dates)-1):
        da, db = week_dates[i], week_dates[i+1]
        if not is_consecutive(da, db):
            continue
        ha = {d['unit'] for d in all_data[da] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING}
        hb = {d['unit'] for d in all_data[db] if d['games'] >= MIN_GAMES and d['setting'] >= HIGH_SETTING}
        for a in ha:
            for b in hb:
                if a != b:
                    for (ra, rb, rc), cnt in rotation_rules.items():
                        if ra == a and rb == b:
                            scores[rc] += cnt * 0.5
                            reasons[rc].append(f"ローテ法則: 台{a}({da})→台{b}({db})→台{rc} ({cnt}回確認)")

    # 5. REB良し差枚悪し台（直近1週間）
    for date in week_dates:
        for d in all_data[date]:
            if d['games'] < MIN_GAMES:
                continue
            if d['rb_prob'] is None or d['rb_prob'] == 0:
                continue
            if d['rb_prob'] <= RB_THRESHOLD and d['diff'] < 0:
                unit = d['unit']
                rb_info = rb_good_map.get(unit)
                if rb_info and rb_info['stay_rate'] >= 0.4:
                    scores[unit] += rb_info['stay_rate'] * 1.5
                    reasons[unit].append(
                        f"{date} REBが良い(1/{d['rb_prob']:.0f})のに差枚{d['diff']:+}枚 → 翌日高設定率{rb_info['stay_rate']*100:.0f}%"
                    )

    # 6. 出しすぎ台のペナルティ（昨日+3000枚以上かつ翌日凹みやすい台）
    for d in yesterday_data:
        if d['diff'] >= 3000:
            unit = d['unit']
            r = overshot_map.get(unit)
            if r and r['avg_next_diff'] < -1000:
                if unit in scores:
                    scores[unit] -= 0.5
                    reasons[unit].append(f"昨日+{d['diff']}枚の出しすぎ → 翌日平均{r['avg_next_diff']:+}枚の傾向")

    # 7. 番台・末尾ボーナス（既にスコアがある台のみ）
    for unit in list(scores.keys()):
        try:
            u = int(unit)
        except:
            continue
        block = (u // 100) * 100
        tail  = u % 10
        br = block_rates.get(block, 0)
        tr = tail_rates.get(tail, 0)
        if br > avg_block * 1.3:
            scores[unit] += 0.5
            reasons[unit].append(f"{block}番台 高設定率{br*100:.1f}%（平均より高）")
        if tr > avg_tail * 1.2:
            scores[unit] += 0.3
            reasons[unit].append(f"末尾{tail} 高設定率{tr*100:.1f}%（平均より高）")

    # =============================
    # 結果出力
    # =============================
    print("\n" + "=" * 60)
    print(f"【{today} の狙い目台】")
    print("=" * 60)

    if not scores:
        print("  スコアが計算できませんでした")
        return

    ranked = sorted(scores.items(), key=lambda x: -x[1])
    print()
    for unit, score in ranked[:15]:
        model = unit_model_map.get(unit, '不明')
        model_short = model.replace('ジャグラー', 'J')
        print(f"  ★ 台{unit} ({model_short})  スコア: {score:.1f}")
        seen = set()
        for r in reasons[unit]:
            if r not in seen:
                print(f"       → {r}")
                seen.add(r)
    print()

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使い方: python predict_today.py <ホール名>")
        print("例:     python predict_today.py 楽園大山店")
        sys.exit(1)
    hall_name     = sys.argv[1]
    folder        = os.path.join("halls", hall_name)
    analysis_path = sys.argv[2] if len(sys.argv) >= 3 else os.path.join("halls", hall_name + '_分析.json')
    predict(folder, analysis_path)