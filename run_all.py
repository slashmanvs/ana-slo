import os
import sys
import subprocess
from datetime import date

def get_halls():
    halls_dir = "halls"
    if not os.path.isdir(halls_dir):
        print(f"hallsフォルダが見つかりません")
        sys.exit(1)
    return sorted([
        d for d in os.listdir(halls_dir)
        if os.path.isdir(os.path.join(halls_dir, d))
    ])

def run(cmd):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout = result.stdout.decode('utf-8') if result.stdout else ''
    stderr = result.stderr.decode('utf-8') if result.stderr else ''
    return stdout, stderr, result.returncode == 0

def process_hall(hall, output_lines):
    header = f"\n{'=' * 60}\n  {hall}\n{'=' * 60}"
    print(header)
    output_lines.append(header)

    # 1. フォーマット正規化
    print("  → フォーマット正規化")
    run(['python', 'normalize_format.py', hall])

    # 2. 設定推定
    print("  → 設定推定")
    run(['python', 'juggler_setting.py', hall])

    # 3. 分析
    print("  → パターン分析")
    stdout, stderr, ok = run(['python', 'analyze_hall.py', hall])
    if not ok:
        msg = f"  ⚠ 分析に失敗しました: {stderr[:200]}"
        print(msg)
        output_lines.append(msg)
        return

    # 4. 予測（出力をキャプチャ）
    print("  → 狙い目予測")
    stdout, stderr, ok = run(['python', 'predict_today.py', hall])
    if stdout:
        print(stdout)
        output_lines.append(stdout)
    if not ok and stderr:
        msg = f"  ⚠ 予測エラー: {stderr[:200]}"
        print(msg)
        output_lines.append(msg)

if __name__ == '__main__':
    halls = sys.argv[1:] if len(sys.argv) >= 2 else get_halls()
    today_str = date.today().strftime('%Y-%m-%d')
    out_path  = f"{today_str}_狙い目.txt"

    print(f"対象ホール: {', '.join(halls)}")
    print(f"出力ファイル: {out_path}\n")

    output_lines = [f"{today_str} 狙い目レポート\n"]

    for hall in halls:
        process_hall(hall, output_lines)

    footer = f"\n{'=' * 60}\n  全ホールの処理が完了しました\n{'=' * 60}\n"
    print(footer)
    output_lines.append(footer)

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(output_lines))

    print(f"→ {out_path} に保存しました")