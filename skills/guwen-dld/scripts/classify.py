# 设置控制台编码为UTF-8
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import os
import shutil
import argparse

CATEGORIES = {
    "医家": [
        "黄帝内经", "难经", "伤寒论", "金匮要略", "千金方", "本草纲目",
        "针灸甲乙经", "针灸大成", "濒湖脉学", "脉经", "伤寒杂病论", 
        "温病条辨", "医学源流论", "四圣心源", "药性歌括四百味", "食疗本草",
        "奇经八脉考", "神农本草经", "扁鹊心书", "肘后备急方",
    ],
    "命理": [
        "渊海子平", "三命通会", "穷通宝鉴", "滴天髓阐微", "神峰通考", 
        "子平真诠", "命理探源", "命理正解", "滴天髓", "五行大义",
        "撼龙经", "疑龙经", "天玉经", "葬书", "入地眼", "地理辨疑",
        "冰鉴", "神相全编", "人相篇", "麻衣相法", "柳庄相法", "相理衡真",
    ],
    "兵家": [
        "孙子兵法", "孙膑兵法", "六韬", "三略", "吴子", "司马法",
        "太白阴经", "百战奇略", "将苑", "兵法二十四篇", "武经总要",
        "三十六计", "历代兵制",
    ],
    "道家": [
        "道德经", "老子", "庄子", "列子", "文始真经", "抱朴子",
        "黄庭经", "阴符经", "太上老君说常清静经", "悟真篇",
        "太乙金华宗旨", "云笈七签", "神仙传", "搜神记", "搜神后记",
        "幽明录", "列仙传", "神异经", "抱朴子内篇", "抱朴子外篇",
    ],
    "儒家": [
        "论语", "孟子", "大学", "中庸", "礼记", "周礼", "仪礼",
        "尚书", "诗经", "易传", "周易", "左传", "公羊传", "谷梁传",
        "孝经", "尔雅", "论语", "孔子家语",
        "朱子家训", "弟子规", "三字经", "千字文", "百家姓",
        "颜氏家训", "呻吟语", "小学", "近思录",
    ],
    "史书": [
        "史记", "汉书", "后汉书", "三国志", "晋书", "宋书", "南史", "北史",
        "隋书", "旧唐书", "新唐书", "旧五代史", "新五代史", "宋史",
        "辽史", "金史", "元史", "明史", "清史稿",
        "资治通鉴", "续资治通鉴", "逸周书", "国语", "战国策",
        "人物志", "唐传奇", "东周列国志",
    ],
    "地理": [
        "徐霞客游记", "东京梦华录", "水经注", "洛阳伽蓝记", "大唐西域记",
        "天下郡国利病书", "读史方舆纪要",
    ],
    "小说": [
        "水浒传", "三国演义", "西游记", "红楼梦", "封神演义",
        "济公全传", "绿野仙踪", "老残游记", "官场现形记",
        "儒林外史", "镜花缘", "初刻拍案惊奇", "二刻拍案惊奇",
        "喻世明言", "警世通言", "醒世恒言",
        "牡丹亭", "西厢记", "桃花扇", "长生殿",
        "聊斋志异", "新齐谐", "阅微草堂笔记", "子不语",
        "陶庵梦忆", "西湖梦寻", "浮生六记", "夜航船",
        "幽梦影", "雨窗录", "冬心集",
    ],
    "诗词文学": [
        "诗经", "楚辞", "文选", "古文观止", "古文辞类纂",
        "唐诗三百首", "宋词三百首", "元曲三百首", "千家诗",
        "文心雕龙", "诗品", "二十四诗品", "沧浪诗话",
        "词概", "词源", "人间词话", "蕙风词话",
    ],
    "蒙学": [
        "三字经", "千字文", "百家姓", "弟子规", "朱子家训",
        "训蒙骈句", "笠翁对韵", "声律启蒙", "幼学琼林",
        "增广贤文", "格言联璧", "名贤集", "菜根谭",
        "小窗幽记", "围炉夜话", "幽梦影",
    ],
    "杂家": [
        "淮南子", "吕氏春秋", "论衡", "风俗通义",
        "颜氏家训", "博物志", "古今谭概", "笑林广记",
        "梦溪笔谈", "天工开物", "齐民要术", "农政全书",
        "智囊", "智囊(选录)", "权谋残卷", "反经", "素书", "长短经",
        "洗冤集录", "折狱龟鉴", "棠阴比事",
        "太平广记", "初刻拍案惊奇", "二刻拍案惊奇",
    ],
    "其他": [
        "心经", "茶经", "棋经十三篇", "中山传信录",
    ]
}

CATEGORY_ALIAS = {}
for cat, books in CATEGORIES.items():
    for book in books:
        CATEGORY_ALIAS[book] = cat
        CATEGORY_ALIAS[book.replace("(", "（").replace(")", "）")] = cat
        CATEGORY_ALIAS[book.replace("（", "(").replace("）", ")")] = cat

def classify_book(filename):
    name = filename.replace(".txt", "")
    
    if name in CATEGORY_ALIAS:
        return CATEGORY_ALIAS[name]
    
    if "内经" in name or "本草" in name or "针灸" in name or "脉" in name or "医" in name:
        return "医家"
    if "命" in name or "相" in name or "风水" in name or "葬" in name or "龙经" in name or "宝鉴" in name:
        return "命理"
    if "兵" in name or "韬" in name or "略" in name or "孙子" in name or "吴子" in name:
        return "兵家"
    if "道" in name or "仙" in name or "丹" in name or "玄" in name or "黄庭" in name:
        return "道家"
    if "儒" in name or "论语" in name or "孟子" in name or "大学" in name or "中庸" in name or "礼记" in name:
        return "儒家"
    if "史" in name or "记" in name or "志" in name or "通鉴" in name:
        return "史书"
    if "游" in name or "记" in name or "录" in name:
        return "地理"
    if "传" in name or "记" in name or "演义" in name or "言" in name or "小说" in name:
        return "小说"
    if "诗" in name or "词" in name or "曲" in name or "文选" in name or "文心" in name:
        return "诗词文学"
    if "三字经" in name or "千字文" in name or "百家姓" in name or "弟子规" in name:
        return "蒙学"
    
    return "其他"

def classify_books(guwen_dir, output_dir=None, generate_catalog=True, quiet=False):
    if output_dir is None:
        output_dir = os.path.dirname(guwen_dir) or os.getcwd()
    
    if not os.path.exists(guwen_dir):
        if not quiet:
            print(f"错误: 目录不存在: {guwen_dir}")
        return
    
    files = [f for f in os.listdir(guwen_dir) if f.endswith(".txt") and f != "all_urls.txt"]
    files.sort()
    
    classified = {}
    for cat in CATEGORIES.keys():
        classified[cat] = []
    classified["其他"] = []
    
    for filename in files:
        cat = classify_book(filename)
        classified[cat].append(filename)
    
    cat_order = ["医家", "命理", "兵家", "道家", "儒家", "史书", "地理", "小说", "诗词文学", "蒙学", "杂家", "其他"]
    
    for cat in cat_order:
        if classified[cat]:
            cat_dir = os.path.join(output_dir, cat)
            os.makedirs(cat_dir, exist_ok=True)
            for f in classified[cat]:
                src = os.path.join(guwen_dir, f)
                dst = os.path.join(cat_dir, f)
                if not os.path.exists(dst):
                    shutil.copy2(src, dst)
    
    if generate_catalog:
        total = 0
        for cat in cat_order:
            if classified[cat]:
                total += len(classified[cat])
        
        catalog = [f"# 书籍目录\n\n", f"总计: {total} 本古籍\n\n", "---\n\n"]
        
        for cat in cat_order:
            if classified[cat]:
                catalog.append(f"## {cat} ({len(classified[cat])}本)\n\n")
                for f in sorted(classified[cat]):
                    name = f.replace(".txt", "")
                    catalog.append(f"- {name}\n")
                catalog.append("\n")
        
        catalog_path = os.path.join(output_dir, "书籍目录.txt")
        with open(catalog_path, 'w', encoding='utf-8') as f:
            f.writelines(catalog)
        if not quiet:
            print(f"目录已生成: {catalog_path}")
    
    return classified

def main():
    parser = argparse.ArgumentParser(description='古籍分类工具')
    parser.add_argument('--input', '-i', default=None, help='古籍目录路径')
    parser.add_argument('--output', '-o', default=None, help='输出目录路径')
    parser.add_argument('--no-catalog', action='store_true', help='不生成目录文件')
    
    args = parser.parse_args()
    
    if args.input:
        guwen_dir = args.input
    else:
        guwen_dir = os.path.join(os.getcwd(), "guwen_books")
    
    if args.output:
        output_dir = args.output
    else:
        output_dir = os.path.dirname(guwen_dir) or os.getcwd()
    
    classified = classify_books(guwen_dir, output_dir, not args.no_catalog)
    
    print("\n分类结果:")
    cat_order = ["医家", "命理", "兵家", "道家", "儒家", "史书", "地理", "小说", "诗词文学", "蒙学", "杂家", "其他"]
    for cat in cat_order:
        if classified.get(cat):
            print(f"  {cat}: {len(classified[cat])}本")

if __name__ == "__main__":
    main()
