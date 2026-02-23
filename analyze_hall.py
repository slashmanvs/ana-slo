import os
import sys
import json
from collections import defaultdict
from datetime import datetime, timedelta

MIN_GAMES = 3000
HIGH_SETTING = 5

# RB確率の設定別基準（機種共通の簡易版）
RB_THRESHOLD = {5: 230.0, 6: 200.0}  # 分母がこれ以下なら高設定相当

def load_all(folder):
    data = []
    for fname in sorted(os.listdir(folder)):
        if not fname.endswith('.txt'):
            continue
        date_str = fname.replace('.txt', '')
        filepath = os.path.join(folder, fname)
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        for line in lines[1:]:
            cols = line.rstrip('\n').split('\t')
            if len(cols) < 10:
                continue
            try:
                games   = int(cols[2].replace(',', ''))
                diff    = int(cols[3].replace(',', '').replace('+', ''))
                # 設定列は最後の列
                setting = int(cols[-1])
                # RB確率はcols[8]（ART列なし形式）
                rb_str  = cols[8]
                rb_prob = float(rb_str.split('/')[1]) if '/' in rb_str and rb_str != '1/0.0' else None
            except:
                continue
            data.append({
                'date': date_str, 'model': cols[0], 'unit': cols[1],
                'games': games, 'diff': diff, 'rb_prob': rb_prob, 'setting': setting
            })
    return data

def next_date(date_str):
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    return (dt + timedelta(days=1)).strftime('%Y-%m-%d')

def is_consecutive(d0, d1):
    try:
        return (datetime.strptime(d1, '%Y-%m-%d') - datetime.strptime(d0, '%Y-%m-%d')).days == 1
    except:
        return False

def analyze(folder):
    all_data = load_all(folder)
    reliable = [d for d in all_data if d['games'] >= MIN_GAMES]

    by_date = defaultdict(list)
    for d in reliable:
        by_date[d['date']].append(d)
    dates = sorted(by_date.keys())

    result = {
        'hall': os.path.basename(folder),
        'period': {'from': dates[0], 'to': dates[-1]},
        'move_rules': [],
        'rotation_rules': [],
        'stay_rates': [],
        'block_rates': {},
        'tail_rates': {},
        'rb_good_diff_bad': [],   # REBいい・差枚悪い台の翌日傾向
        'overshot_nextday': {},   # 出しすぎ翌日の凹み傾向
    }

    # =============================
    # 翌日移動ルール・据え置き率
    # =============================
    move_count = defaultdict(lambda: defaultdict(int))
    drop_count = defaultdict(int)
    stay_count = defaultdict(int)

    for date in dates:
        nd = next_date(date)
        if nd not in by_date:
            continue
        next_highs = {d['unit'] for d in by_date[nd] if d['setting'] >= HIGH_SETTING}
        for d in by_date[date]:
            if d['setting'] < HIGH_SETTING:
                continue
            unit = d['unit']
            if unit in next_highs:
                stay_count[unit] += 1
            else:
                drop_count[unit] += 1
                for to_unit in next_highs:
                    move_count[unit][to_unit] += 1

    for unit in set(list(stay_count.keys()) + list(drop_count.keys())):
        s = stay_count[unit]
        total = s + drop_count[unit]
        if total >= 3:
            result['stay_rates'].append({'unit': unit, 'stay': s, 'total': total, 'rate': s/total})
    result['stay_rates'].sort(key=lambda x: -x['rate'])

    for from_unit, to_map in move_count.items():
        total = drop_count[from_unit]
        if total < 5:
            continue
        for to_unit, cnt in to_map.items():
            rate = cnt / total
            if rate >= 0.5:
                result['move_rules'].append({'from': from_unit, 'to': to_unit, 'rate': rate, 'cnt': cnt, 'total': total})
    result['move_rules'].sort(key=lambda x: -x['rate'])

    # =============================
    # A→B→C ローテーション
    # =============================
    triple_count = defaultdict(int)
    for i in range(len(dates)-2):
        d0, d1, d2 = dates[i], dates[i+1], dates[i+2]
        if not (is_consecutive(d0, d1) and is_consecutive(d1, d2)):
            continue
        h0 = {d['unit'] for d in by_date[d0] if d['setting'] >= HIGH_SETTING}
        h1 = {d['unit'] for d in by_date[d1] if d['setting'] >= HIGH_SETTING}
        h2 = {d['unit'] for d in by_date[d2] if d['setting'] >= HIGH_SETTING}
        for a in h0:
            for b in h1:
                if a != b:
                    for c in h2:
                        if b != c:
                            triple_count[(a, b, c)] += 1
    for (a, b, c), cnt in triple_count.items():
        if cnt >= 3:
            result['rotation_rules'].append({'a': a, 'b': b, 'c': c, 'cnt': cnt})
    result['rotation_rules'].sort(key=lambda x: -x['cnt'])

    # =============================
    # 番台・末尾別高設定率
    # =============================
    block_high = defaultdict(int); block_total = defaultdict(int)
    tail_high  = defaultdict(int); tail_total  = defaultdict(int)
    for d in reliable:
        try:
            u = int(d['unit'])
        except:
            continue
        block = (u // 100) * 100
        tail  = u % 10
        block_total[block] += 1; tail_total[tail] += 1
        if d['setting'] >= HIGH_SETTING:
            block_high[block] += 1; tail_high[tail] += 1
    result['block_rates'] = {str(b): {'high': block_high[b], 'total': block_total[b], 'rate': block_high[b]/block_total[b]}
                              for b in block_total if block_total[b] >= 10}
    result['tail_rates']  = {str(t): {'high': tail_high[t],  'total': tail_total[t],  'rate': tail_high[t]/tail_total[t]}
                              for t in tail_total  if tail_total[t]  >= 5}

    # =============================
    # REBいい・差枚悪い台の翌日傾向
    # =============================
    # RB確率が設定5相当(1/230以下)なのに差枚がマイナスの台 → 翌日据え置き率
    rb_good_diff_bad_stay  = defaultdict(int)
    rb_good_diff_bad_total = defaultdict(int)
    rb_good_diff_bad_next_setting = defaultdict(list)

    for date in dates:
        nd = next_date(date)
        if nd not in by_date:
            continue
        next_by_unit = {d['unit']: d for d in by_date[nd]}

        for d in by_date[date]:
            if d['rb_prob'] is None or d['rb_prob'] == 0:
                continue
            # RBが設定5相当以上（確率の分母が小さい＝良い）かつ差枚マイナス
            rb_good = d['rb_prob'] <= RB_THRESHOLD[5]
            diff_bad = d['diff'] < 0

            if rb_good and diff_bad:
                unit = d['unit']
                rb_good_diff_bad_total[unit] += 1
                if unit in next_by_unit:
                    nd_setting = next_by_unit[unit]['setting']
                    rb_good_diff_bad_next_setting[unit].append(nd_setting)
                    if nd_setting >= HIGH_SETTING:
                        rb_good_diff_bad_stay[unit] += 1

    for unit, total in rb_good_diff_bad_total.items():
        if total < 3:
            continue
        stay = rb_good_diff_bad_stay[unit]
        next_settings = rb_good_diff_bad_next_setting[unit]
        avg_next = sum(next_settings) / len(next_settings) if next_settings else 0
        result['rb_good_diff_bad'].append({
            'unit': unit,
            'total': total,
            'stay': stay,
            'stay_rate': stay / total,
            'avg_next_setting': round(avg_next, 2)
        })
    result['rb_good_diff_bad'].sort(key=lambda x: -x['stay_rate'])

    # =============================
    # 出しすぎ翌日の凹み傾向
    # =============================
    # 1台が+3000枚以上出した翌日の設定傾向
    overshot_next_high   = defaultdict(int)  # unit -> 翌日高設定回数
    overshot_next_total  = defaultdict(int)  # unit -> 翌日データあり回数
    overshot_next_diff   = defaultdict(list) # unit -> 翌日差枚リスト

    # ホール全体で出しすぎた日の翌日傾向
    hall_overshot_days = 0
    hall_overshot_next_avg_setting = []

    for date in dates:
        nd = next_date(date)
        if nd not in by_date:
            continue
        next_by_unit = {d['unit']: d for d in by_date[nd]}

        # ホール全体の出しすぎチェック
        big_winners = [d for d in by_date[date] if d['diff'] >= 3000]
        if len(big_winners) >= 3:
            hall_overshot_days += 1
            next_settings = [d['setting'] for d in by_date[nd]]
            if next_settings:
                hall_overshot_next_avg_setting.append(sum(next_settings)/len(next_settings))

        for d in by_date[date]:
            if d['diff'] < 3000:
                continue
            unit = d['unit']
            overshot_next_total[unit] += 1
            if unit in next_by_unit:
                nd_data = next_by_unit[unit]
                overshot_next_diff[unit].append(nd_data['diff'])
                if nd_data['setting'] >= HIGH_SETTING:
                    overshot_next_high[unit] += 1

    # 台別出しすぎ翌日
    overshot_list = []
    for unit, total in overshot_next_total.items():
        if total < 3:
            continue
        high = overshot_next_high[unit]
        diffs = overshot_next_diff[unit]
        avg_diff = sum(diffs) / len(diffs) if diffs else 0
        overshot_list.append({
            'unit': unit,
            'total': total,
            'next_high': high,
            'next_high_rate': high / total,
            'avg_next_diff': round(avg_diff)
        })
    overshot_list.sort(key=lambda x: x['avg_next_diff'])

    hall_avg = sum(hall_overshot_next_avg_setting) / len(hall_overshot_next_avg_setting) if hall_overshot_next_avg_setting else None
    result['overshot_nextday'] = {
        'unit_list': overshot_list,
        'hall_overshot_days': hall_overshot_days,
        'hall_avg_next_setting': round(hall_avg, 2) if hall_avg else None
    }

    # =============================
    # 日別・機種別 強さスコア（10段階）
    # =============================
    # 全期間の機種一覧
    all_models = sorted(set(d['model'] for d in reliable))

    # 全期間の統計（正規化の基準用）
    model_max_high   = defaultdict(int)   # 機種ごとの最大高設定台数
    model_max_total  = defaultdict(int)   # 機種ごとの最大総台数
    hall_max_high    = 0                  # ホール全体の最大高設定台数

    for date in dates:
        day_data = by_date[date]
        by_model = defaultdict(list)
        for d in day_data:
            by_model[d['model']].append(d)
        day_high = sum(1 for d in day_data if d['setting'] >= HIGH_SETTING)
        hall_max_high = max(hall_max_high, day_high)
        for model, mdata in by_model.items():
            model_max_high[model]  = max(model_max_high[model],  sum(1 for d in mdata if d['setting'] >= HIGH_SETTING))
            model_max_total[model] = max(model_max_total[model], len(mdata))

    # 日別スコア計算
    daily_strength = {}  # date -> {model: score, '_hall': score}

    for date in dates:
        day_data = by_date[date]
        by_model = defaultdict(list)
        for d in day_data:
            by_model[d['model']].append(d)

        day_scores = {}

        # 機種別スコア
        for model in all_models:
            mdata = by_model.get(model, [])
            if not mdata:
                day_scores[model] = None
                continue
            total = len(mdata)
            high_cnt = sum(1 for d in mdata if d['setting'] >= HIGH_SETTING)
            avg_setting = sum(d['setting'] for d in mdata) / total

            # 3指標を0〜1に正規化
            s_high_cnt   = high_cnt / model_max_high[model]   if model_max_high[model]  > 0 else 0
            s_avg_setting = (avg_setting - 1) / 5.0           # 設定1〜6を0〜1に
            s_high_rate  = (high_cnt / total) / (model_max_high[model] / model_max_total[model]) if model_max_total[model] > 0 and model_max_high[model] > 0 else 0
            s_high_rate  = min(s_high_rate, 1.0)

            # 重み: 高設定台数40% + 平均設定30% + 高設定率30%
            raw = s_high_cnt * 0.4 + s_avg_setting * 0.3 + s_high_rate * 0.3
            score = round(raw * 10, 1)
            day_scores[model] = min(score, 10.0)

        # ホール全体のジャグラー力
        day_high = sum(1 for d in day_data if d['setting'] >= HIGH_SETTING)
        day_total = len(day_data)
        hall_score_raw = (day_high / hall_max_high) * 0.5 + (day_high / day_total / 0.15) * 0.5 if day_total > 0 and hall_max_high > 0 else 0
        day_scores['_hall'] = round(min(hall_score_raw * 10, 10.0), 1)

        daily_strength[date] = day_scores

    result['daily_strength'] = daily_strength
    result['models'] = all_models

    # =============================
    # 特定日の傾向（7のつく日・ゾロ目）
    # =============================
    special_patterns = {
        '7のつく日': [],   # 7, 17, 27日
        'ゾロ目':    [],   # 11, 22日
        '通常日':    [],
    }

    for date in dates:
        day = int(date.split('-')[2])
        day_data = by_date[date]
        high_cnt   = sum(1 for d in day_data if d['setting'] >= HIGH_SETTING)
        total_cnt  = len(day_data)
        avg_setting = sum(d['setting'] for d in day_data) / total_cnt if total_cnt > 0 else 0
        hall_s = day_data  # 参照用

        entry = {
            'date': date,
            'high_cnt': high_cnt,
            'total': total_cnt,
            'high_rate': high_cnt / total_cnt if total_cnt > 0 else 0,
            'avg_setting': round(avg_setting, 2)
        }

        if day in (7, 17, 27):
            special_patterns['7のつく日'].append(entry)
        elif day in (11, 22):
            special_patterns['ゾロ目'].append(entry)
        else:
            special_patterns['通常日'].append(entry)

    # 集計
    special_day_summary = {}
    for label, entries in special_patterns.items():
        if not entries:
            special_day_summary[label] = None
            continue
        avg_high_cnt   = sum(e['high_cnt']   for e in entries) / len(entries)
        avg_high_rate  = sum(e['high_rate']  for e in entries) / len(entries)
        avg_setting    = sum(e['avg_setting'] for e in entries) / len(entries)
        special_day_summary[label] = {
            'days': len(entries),
            'avg_high_cnt':  round(avg_high_cnt, 1),
            'avg_high_rate': round(avg_high_rate, 3),
            'avg_setting':   round(avg_setting, 2),
            'dates': [e['date'] for e in entries]
        }

    result['special_day_summary'] = special_day_summary


    return result

def print_report(result):
    print(f"ホール: {result['hall']}  期間: {result['period']['from']} 〜 {result['period']['to']}\n")

    print("=" * 60)
    print("【台番号ローテーション】")
    print("=" * 60)
    for r in result['rotation_rules']:
        print(f"  台{r['a']} → 台{r['b']} → 台{r['c']}  ({r['cnt']}回確認)")

    print("\n" + "=" * 60)
    print("【翌日移動法則】")
    print("=" * 60)
    print("\n  ■ 据え置きされやすい台")
    for r in result['stay_rates'][:10]:
        print(f"  台{r['unit']}: {r['stay']}/{r['total']}回 ({r['rate']*100:.0f}%)")
    print("\n  ■ 移動先パターン（5回以上落として50%以上）")
    for r in result['move_rules']:
        print(f"  台{r['from']}が落ちた翌日 → 台{r['to']} ({r['cnt']}/{r['total']}回, {r['rate']*100:.0f}%)")

    print("\n" + "=" * 60)
    print("【番台・末尾傾向】")
    print("=" * 60)
    print("  番台別:")
    for b, v in sorted(result['block_rates'].items(), key=lambda x: -x[1]['rate']):
        print(f"  {b}番台: {v['high']}/{v['total']}台 ({v['rate']*100:.1f}%)")
    print("  末尾別:")
    for t, v in sorted(result['tail_rates'].items(), key=lambda x: -x[1]['rate']):
        print(f"  末尾{t}: {v['high']}/{v['total']}台 ({v['rate']*100:.1f}%)")

    print("\n" + "=" * 60)
    print("【日別・機種別 強さスコア（10段階）】")
    print("=" * 60)
    models = result.get('models', [])
    daily  = result.get('daily_strength', {})
    # 直近30日のみ表示
    recent_dates = sorted(daily.keys())[-30:]
    # ヘッダー
    short_models = [m.replace('ジャグラー','J').replace('ネオアイムJEX','ネオアイム').replace('ファンキーJ2','ファンキー').replace('ゴーゴーJ3','ゴーゴー').replace('ハッピーJVIII','ハッピー').replace('ミスターJ','ミスター').replace('ウルトラミラクルJ','ウルトラ').replace('マイJV','マイJ') for m in models]
    header = "  日付       ホール " + " ".join(f"{s[:5]:>5}" for s in short_models)
    print(header)
    print("  " + "-" * (len(header) - 2))
    for date in recent_dates:
        day = daily[date]
        hall_s = day.get('_hall', 0) or 0
        bar = "█" * int(hall_s) if hall_s else " "
        row = f"  {date}  {hall_s:4.1f} "
        for model in models:
            s = day.get(model)
            row += f" {s:5.1f}" if s is not None else "    - "
        print(row)
    print("=" * 60)
    if result['rb_good_diff_bad']:
        for r in result['rb_good_diff_bad'][:10]:
            print(f"  台{r['unit']}: {r['stay']}/{r['total']}回翌日高設定 ({r['stay_rate']*100:.0f}%) 翌日平均設定{r['avg_next_setting']}")
    else:
        print("  該当データなし")


    print("\n" + "=" * 60)
    print("【特定日の傾向（7のつく日・ゾロ目）】")
    print("=" * 60)
    summary = result.get('special_day_summary', {})
    normal = summary.get('通常日')
    for label in ['7のつく日', 'ゾロ目', '通常日']:
        v = summary.get(label)
        if not v:
            print(f"  {label}: データなし")
            continue
        diff = ""
        if normal and label != '通常日':
            diff_cnt  = v['avg_high_cnt']  - normal['avg_high_cnt']
            diff_rate = v['avg_high_rate'] - normal['avg_high_rate']
            diff = f"  (通常比 高設定台数{diff_cnt:+.1f}, 高設定率{diff_rate*100:+.1f}%)"
        print(f"  {label} ({v['days']}日): 平均高設定{v['avg_high_cnt']}台 / 高設定率{v['avg_high_rate']*100:.1f}% / 平均設定{v['avg_setting']}{diff}")

    print("\n" + "=" * 60)
    print("【出しすぎ翌日の凹み傾向】")
    print("=" * 60)
    ov = result['overshot_nextday']
    if ov['hall_avg_next_setting']:
        print(f"  ホール全体が出しすぎた日({ov['hall_overshot_days']}日): 翌日平均設定 {ov['hall_avg_next_setting']}")
    print("  台別（+3000枚以上の翌日）:")
    for r in ov['unit_list'][:10]:
        print(f"  台{r['unit']}: {r['total']}回中翌日高設定{r['next_high']}回({r['next_high_rate']*100:.0f}%) 翌日平均差枚{r['avg_next_diff']:+}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使い方: python analyze_hall.py <ホール名>")
        print("例:     python analyze_hall.py 楽園大山店")
        sys.exit(1)

    hall_name = sys.argv[1]
    folder = os.path.join("halls", hall_name)
    result = analyze(folder)
    print_report(result)

    if len(sys.argv) >= 3:
        out_path = sys.argv[2]
    else:
        out_path = os.path.join("halls", hall_name + '_分析.json')

    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n→ 分析結果を {out_path} に保存しました")