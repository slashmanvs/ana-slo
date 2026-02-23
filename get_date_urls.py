from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from urllib.parse import quote
from datetime import date, timedelta
from bs4 import BeautifulSoup
import os
import sys
import time

import sys

if len(sys.argv) < 2:
    print("使い方: python get_date_urls.py <ホール名> [都道府県]")
    print("例:     python get_date_urls.py 楽園大山店")
    print("例:     python get_date_urls.py 楽園大山店 大阪府")
    sys.exit(1)

HALL_NAME = sys.argv[1]
PREFECTURE = sys.argv[2] if len(sys.argv) >= 3 else "東京都"
HALL_SLUG = HALL_NAME + "-データ一覧"
TOP_URL   = f"https://ana-slo.com/ホールデータ/{PREFECTURE}/{HALL_SLUG}/"
HALL_DIR  = os.path.join("halls", HALL_NAME)

# 2日前から過去100日分
start_date = date.today() - timedelta(days=1)
date_list = [(start_date - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(100)]

options = Options()
profile_path = os.path.expanduser("~/Library/Application Support/Firefox/Profiles/")
profiles = [p for p in os.listdir(profile_path) if "default-release" in p]
if profiles:
    full_path = os.path.join(profile_path, profiles[0])
    print(f"プロファイル使用: {full_path}")
    options.add_argument("-profile")
    options.add_argument(full_path)

driver = webdriver.Firefox(options=options)

def parse_and_save(page_source, date_str):
    soup = BeautifulSoup(page_source, 'html.parser')
    table = soup.find('table', id='all_data_table')
    if not table:
        print(f"  → テーブルが見つかりませんでした（データなし）")
        return False

    headers = [th.text.strip() for th in table.find('thead').find_all('th')]

    # ART・ART確率・設定列を除外（juggler_setting.pyで追加するため）
    exclude_cols = {'ART', 'ART確率', '設定'}
    keep_idx = [i for i, h in enumerate(headers) if h not in exclude_cols]
    clean_headers = [headers[i] for i in keep_idx]

    rows = table.find('tbody').find_all('tr')
    lines = ['\t'.join(clean_headers)]
    for row in rows:
        cells = [td.text.strip() for td in row.find_all('td')]
        if cells and 'ジャグラー' in cells[0]:
            clean_cells = [cells[i] for i in keep_idx if i < len(cells)]
            lines.append('\t'.join(clean_cells))

    jagular_count = len(lines) - 1  # ヘッダー除く
    if jagular_count == 0:
        print(f"  → ジャグラーのデータがありませんでした")
        return False

    os.makedirs(HALL_DIR, exist_ok=True)
    filename = os.path.join(HALL_DIR, f"{date_str}.txt")
    with open(filename, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"  → ジャグラー {jagular_count}台を {filename} に保存しました")
    return True

try:
    # トップページを開く
    print(f"トップページにアクセス中...")
    driver.get(quote(TOP_URL, safe=":/?=&#-."))
    time.sleep(5)
    print(f"トップページタイトル: {driver.title}")

    # 広告削除 + vignette無効化Cookie
    driver.add_cookie({"name": "fccdcf", "value": "[]", "domain": ".ana-slo.com"})
    driver.add_cookie({"name": "googinterstitial", "value": "0", "domain": ".ana-slo.com"})
    driver.execute_script("""
        document.querySelectorAll('iframe').forEach(el => el.remove());
        document.querySelectorAll('ins.adsbygoogle').forEach(el => el.remove());
    """)
    time.sleep(1)

    # 全リンクを取得
    links = driver.find_elements(By.CSS_SELECTOR, ".table-data-cell a")
    href_map = {}
    for link in links:
        href = link.get_attribute("href")
        if href:
            for d in date_list:
                if d in href:
                    href_map[d] = link
                    break

    print(f"対象日付: {len(date_list)}日, リンク発見: {len(href_map)}件\n")

    for date_str in date_list:
        filename = os.path.join(HALL_DIR, f"{date_str}.txt")

        # ファイルが既にあればスキップ
        if os.path.exists(filename):
            print(f"[SKIP] {date_str} (既存ファイルあり)")
            continue

        if date_str not in href_map:
            print(f"[SKIP] {date_str} (リンクなし)")
            continue

        print(f"[GET]  {date_str}")

        # トップページに戻る
        driver.get(quote(TOP_URL, safe=":/?=&#-."))
        time.sleep(4)

        # 広告削除
        driver.execute_script("""
            document.querySelectorAll('iframe').forEach(el => el.remove());
            document.querySelectorAll('ins.adsbygoogle').forEach(el => el.remove());
        """)
        time.sleep(1)

        # リンクを再取得してクリック
        links = driver.find_elements(By.CSS_SELECTOR, ".table-data-cell a")
        target_link = None
        for link in links:
            href = link.get_attribute("href")
            if href and date_str in href:
                target_link = link
                break

        if target_link:
            driver.execute_script("arguments[0].scrollIntoView(true);", target_link)
            time.sleep(1)
            ActionChains(driver).move_to_element(target_link).click().perform()
            time.sleep(5)
            parse_and_save(driver.page_source, date_str)
        else:
            print(f"  → リンクが見つかりませんでした")

        time.sleep(2)

    print("\n全日付の処理が完了しました")

finally:
    input("Enterキーで終了...")
    driver.quit()