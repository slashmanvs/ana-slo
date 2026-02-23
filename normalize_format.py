import os
import sys

# 統一後のヘッダー（ART列なし）
TARGET_HEADER = '機種名\t台番号\tG数\t差枚\tBB\tRB\t合成確率\tBB確率\tRB確率\t設定'

def normalize_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    if not lines:
        return

    header_cols = lines[0].rstrip('\n').split('\t')
    has_art     = 'ART' in header_cols
    has_setting = '設定' in header_cols

    # 既に正規化済みか判定
    if not has_art and has_setting:
        # 値も入っているか確認
        for line in lines[1:]:
            cols = line.rstrip('\n').split('\t')
            if len(cols) >= len(header_cols):
                print(f"[SKIP] {filepath}")
                return
            break

    if has_art:
        # ART列あり形式
        # 機種名(0) 台番号(1) G数(2) 差枚(3) BB(4) RB(5) ART(6) 合成確率(7) BB確率(8) RB確率(9) ART確率(10) 設定(11)
        def extract(cols):
            if len(cols) < 10:
                return None
            return [cols[0], cols[1], cols[2], cols[3], cols[4], cols[5],
                    cols[7], cols[8], cols[9]]  # ART・ART確率・設定を除く
    else:
        # ART列なし形式（設定列なし）
        # 機種名(0) 台番号(1) G数(2) 差枚(3) BB(4) RB(5) 合成確率(6) BB確率(7) RB確率(8)
        def extract(cols):
            if len(cols) < 9:
                return None
            return [cols[0], cols[1], cols[2], cols[3], cols[4], cols[5],
                    cols[6], cols[7], cols[8]]

    new_lines = [TARGET_HEADER + '\t設定\n']  # 設定列は後でjuggler_setting.pyが埋める
    # ※ここでは設定列を空で追加（juggler_setting.pyで上書きされる）
    new_lines = [TARGET_HEADER.replace('\t設定', '') + '\n']  # 設定なしで保存

    skipped = 0
    for line in lines[1:]:
        cols = line.rstrip('\n').split('\t')
        extracted = extract(cols)
        if extracted is None:
            skipped += 1
            continue
        new_lines.append('\t'.join(extracted) + '\n')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    mode = "ART列あり→なし変換" if has_art else "設定列除去"
    print(f"[DONE] {filepath}  ({mode}, スキップ{skipped}行)")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使い方: python normalize_format.py <ホール名>")
        print("例:     python normalize_format.py 楽園大山店")
        sys.exit(1)

    hall_name = sys.argv[1]
    target    = os.path.join("halls", hall_name)

    if not os.path.isdir(target):
        print(f"フォルダが見つかりません: {target}")
        sys.exit(1)

    files = sorted([f for f in os.listdir(target) if f.endswith('.txt')])
    print(f"{target} 内の {len(files)} ファイルを正規化します\n")

    for fname in files:
        normalize_file(os.path.join(target, fname))

    print("\n完了！次に juggler_setting.py を実行してください。")