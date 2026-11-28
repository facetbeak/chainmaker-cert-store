import sys
import urllib.error

from check_mock import main


if __name__ == "__main__":
    try:
        print("本验证会在 cc71 新增并撤销一份 TEST 证书，不操作其他证书。")
        main("chainmaker")
    except (RuntimeError, KeyError, ValueError, urllib.error.URLError) as error:
        print(f"FAIL：{error}；如交易结果不明，请先核查链上状态再重试。", file=sys.stderr)
        sys.exit(1)
