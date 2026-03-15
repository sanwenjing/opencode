# 设置控制台编码为UTF-8
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import os
import re
import requests
from urllib.parse import urljoin

BASE_URL = "https://www.gushiwen.cn"

CATEGORIES = [
    "/guwen/",
    "/guwen/tingwei.aspx?type=c",
    "/guwen/tingwei.aspx?type=z",
    "/guwen/tingwei.aspx?type=j",
]

def get_all_book_urls():
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    })
    
    all_urls = []
    
    for cat_url in CATEGORIES:
        url = BASE_URL + cat_url
        print(f"正在抓取: {url}")
        try:
            resp = session.get(url, timeout=30)
            resp.encoding = 'utf-8'
            html = resp.text
            
            pattern = r'href="(/guwen/bookv_[^"]+\.aspx)"'
            matches = re.findall(pattern, html)
            
            for match in matches:
                full_url = urljoin(BASE_URL, match)
                if full_url not in all_urls:
                    all_urls.append(full_url)
            
            print(f"  发现 {len(matches)} 个链接")
        except Exception as e:
            print(f"  错误: {e}")
    
    return all_urls

if __name__ == '__main__':
    urls = get_all_book_urls()
    print(f"\n共获取 {len(urls)} 个书籍URL")
    
    output_dir = os.path.join(os.getcwd(), "guwen_books")
    os.makedirs(output_dir, exist_ok=True)
    
    urls_file = os.path.join(output_dir, "all_urls.txt")
    with open(urls_file, 'w', encoding='utf-8') as f:
        for url in urls:
            f.write(url + '\n')
    
    print(f"URL列表已保存到: {urls_file}")
