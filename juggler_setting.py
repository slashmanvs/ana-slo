import os
import sys

SETTING_TABLE = {
    "ネオアイムジャグラーEX": {
        1: (176.3, 364.1), 2: (165.8, 315.7), 3: (158.8, 290.7),
        4: (150.1, 255.1), 5: (140.6, 218.5), 6: (130.7, 185.8),
    },
    "マイジャグラーV": {
        1: (176.3, 431.2), 2: (165.8, 364.1), 3: (156.0, 315.7),
        4: (144.9, 264.3), 5: (133.1, 218.5), 6: (120.8, 185.8),
    },
    "ファンキージャグラー2": {
        1: (176.3, 364.1), 2: (168.7, 321.8), 3: (160.0, 290.7),
        4: (149.4, 252.5), 5: (138.9, 218.5), 6: (127.0, 185.8),
    },
    "ゴーゴージャグラー3": {
        1: (185.8, 431.2), 2: (172.5, 364.1), 3: (160.0, 315.7),
        4: (148.0, 264.3), 5: (136.1, 218.5), 6: (124.2, 185.8),
    },
    "ハッピージャグラーVIII": {
        1: (176.3, 364.1), 2: (163.8, 315.7), 3: (154.2, 281.3),
        4: (143.4, 245.7), 5: (132.3, 210.2), 6: (121.8, 185.8),
    },
    "ミスタージャグラー": {
        1: (185.8, 431.2), 2: (172.5, 364.1), 3: (160.0, 315.7),
        4: (148.0, 264.3), 5: (136.1, 218.5), 6: (124.2, 185.8),
    },
    "ウルトラミラクルジャグラー": {
        1: (185.8, 431.2), 2: (172.5, 364.1), 3: (160.0, 315.7),
        4: (148.0, 264.3), 5: (136.1, 218.5), 6: (124.2, 185.8),
    },
}

# ART列なし前提の列インデックス
# 機種名(0) 台番号(1) G数(2) 差枚(3) BB(4) RB(5) 合成確率(6) BB確率(7) RB確率(8)
IDX_GOUSEI = 6
IDX_RB     = 8
MIN_COLS   = 9

def parse_prob(prob_str):
    try:
        return float(prob_str.split('/')[1])
    except:
        return None

def estimate_setting(model, gousei, rb):
    table = SETTING_TABLE.get(model, SETTING_TABLE["ネオアイムジャグラーEX"])
    best_setting = 1
    best_score = float('inf')
    for setting, (t_gousei, t_rb) in table.items():
        if gousei is None or rb is None:
            continue
        score = abs(gousei - t_gousei) / t_gousei + abs(rb - t_rb) / t_rb
        if score < best_score:
            best_score = score
            best_setting = setting
    return best_setting

def process_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    if not lines:
        return

    header_cols = lines[0].rstrip('\n').split('\t')

    if '設定' in header_cols:
        print(f"[SKIP] {filepath} (設定列が既にあります)")
        return

    new_lines = ['\t'.join(header_cols) + '\t設定\n']
    for line in lines[1:]:
        cols = line.rstrip('\n').split('\t')
        if len(cols) < MIN_COLS:
            new_lines.append(line)
            continue
        model   = cols[0]
        gousei  = parse_prob(cols[IDX_GOUSEI])
        rb      = parse_prob(cols[IDX_RB])
        setting = estimate_setting(model, gousei, rb)
        new_lines.append(line.rstrip('\n') + f'\t{setting}\n')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print(f"[DONE] {filepath}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使い方: python juggler_setting.py <ホール名>")
        print("例:     python juggler_setting.py 楽園大山店")
        sys.exit(1)

    hall_name = sys.argv[1]
    target    = os.path.join("halls", hall_name)

    if not os.path.isdir(target):
        print(f"フォルダが見つかりません: {target}")
        sys.exit(1)

    files = sorted([f for f in os.listdir(target) if f.endswith('.txt')])
    print(f"{target} 内の {len(files)} ファイルを処理します\n")

    for fname in files:
        process_file(os.path.join(target, fname))

    print("\n完了！")
