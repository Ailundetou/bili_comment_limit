
import requests
import time
import logging
import json
from getpass import getpass

# ========== 配置区域 ==========

DYNAMIC_ID = json.loads(open("config.json", "r", encoding="utf-8").read()).get("DYNAMIC_ID")

# 评论数量上限
MAX_COMMENTS = 10

# 检测间隔（秒）
CHECK_INTERVAL = 5

# 删除操作间隔（秒）
DELETE_INTERVAL = 2

# False：实际删除
# True：仅测试，不删除
DRY_RUN = False

# ==============================

BASE_URL = "https://api.bilibili.com"

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            "bili_comment.log",
            encoding="utf-8"
        )
    ]
)

session = requests.Session()

session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": f"https://t.bilibili.com/{DYNAMIC_ID}",
    "Origin": "https://www.bilibili.com"
})


class APIError(Exception):
    pass


def request_api(path, method="GET", **kwargs):
    response = session.request(
        method,
        BASE_URL + path,
        timeout=15,
        **kwargs
    )

    response.raise_for_status()
    result = response.json()

    if result.get("code") != 0:
        raise APIError(
            f"接口错误：{result.get('code')} "
            f"{result.get('message')}"
        )

    return result.get("data")


def login():
    """输入登录凭证并验证账号。"""

    sessdata = json.loads(open("config.json", "r", encoding="utf-8").read()).get("sessdata")
    csrf = json.loads(open("config.json", "r", encoding="utf-8").read()).get("csrf")

    if not sessdata or not csrf:
        raise APIError("登录凭证不能为空")

    session.cookies.set(
        "SESSDATA", sessdata,
        domain=".bilibili.com"
    )

    session.cookies.set(
        "bili_jct", csrf,
        domain=".bilibili.com"
    )

    data = request_api("/x/web-interface/nav")

    if not data.get("isLogin"):
        raise APIError("登录失败，请检查 Cookie")

    logging.info(
        f"登录成功：{data['uname']} "
        f"UID={data['mid']}"
    )

    return str(data["mid"]), csrf


def get_dynamic():
    """获取指定动态详情。"""

    data = request_api(
        "/x/polymer/web-dynamic/v1/detail",
        params={"id": DYNAMIC_ID}
    )

    item = data["item"]

    if str(item["id_str"]) != DYNAMIC_ID:
        raise APIError("动态 ID 不匹配")

    return item


def get_comment_info(item, uid):
    """检查动态归属并识别评论区。"""

    author = item["modules"]["module_author"]

    if str(author["mid"]) != uid:
        raise APIError(
            "该动态不属于当前登录账号，停止运行"
        )

    basic = item["basic"]

    oid = basic["comment_id_str"]
    comment_type = int(basic["comment_type"])

    # 仅允许独立的图文或文字动态，
    # 避免误删关联视频或专栏的评论。
    if comment_type not in (11, 17):
        raise APIError("不支持此动态评论区类型")

    if not oid or not str(oid).isdigit():
        raise APIError("评论区 ID 无效")

    count = int(
        item["modules"]["module_stat"]
        ["comment"]["count"]
    )

    return str(oid), comment_type, count


def get_comments_oldest_first(oid, comment_type):
    """分页获取一级评论，去重后按发布时间从早到晚排列。"""

    page = 1
    page_size = 20
    comments = {}

    while True:
        data = request_api(
            "/x/v2/reply",
            params={
                "oid": oid,
                "type": comment_type,
                "sort": 0,
                "pn": page,
                "ps": page_size,
                "nohot": 1
            }
        )
        replies = data.get("replies") or []
        for reply in replies:
            comments[str(reply["rpid"])] = reply

        if len(replies) < page_size:
            return sorted(
                comments.values(),
                key=lambda reply: (int(reply["ctime"]), int(reply["rpid"]))
            )

        page += 1


def delete_comment(oid, comment_type, rpid, csrf):
    """删除指定评论。"""

    if DRY_RUN:
        logging.info(f"[测试模式] 将删除：{rpid}")
        return

    request_api(
        "/x/v2/reply/del",
        method="POST",
        data={
            "oid": oid,
            "type": comment_type,
            "rpid": rpid,
            "csrf": csrf
        }
    )

    logging.info(f"删除成功：RPID={rpid}")


def main():
    uid, csrf = login()

    item = get_dynamic()
    oid, comment_type, count = get_comment_info(
        item, uid
    )

    logging.info(f"目标动态：{DYNAMIC_ID}")
    logging.info(f"评论区 ID：{oid}")
    logging.info(f"评论区类型：{comment_type}")
    logging.info(f"评论上限：{MAX_COMMENTS}")
    logging.info(f"检测间隔：{CHECK_INTERVAL} 秒")
    logging.info(f"测试模式：{DRY_RUN}")
    logging.info("开始监控，按 Ctrl+C 停止")

    deleted_rpids = set()
    consecutive_errors = 0

    while True:
        try:
            item = get_dynamic()

            current_oid, current_type, count = (
                get_comment_info(item, uid)
            )

            # 评论区发生变化时立即停止
            if (
                current_oid != oid
                or current_type != comment_type
            ):
                raise APIError("评论区信息发生变化")

            logging.info(
                f"当前评论：{count}/{MAX_COMMENTS}"
            )

            if count > MAX_COMMENTS:
                logging.info(
                    f"超出上限 {count - MAX_COMMENTS} 条"
                )

                replies = get_comments_oldest_first(
                    oid, comment_type
                )

                if not replies:
                    raise APIError(
                        "评论数量超限，但无法获取评论列表"
                    )

                deleted_rpids.intersection_update(
                    str(reply["rpid"]) for reply in replies
                )
                if deleted_rpids:
                    logging.warning("等待服务器更新评论数据")
                    time.sleep(CHECK_INTERVAL)
                    continue

                remaining = count - MAX_COMMENTS
                for reply in replies:
                    fresh_oid, fresh_type, fresh_count = (
                        get_comment_info(get_dynamic(), uid)
                    )
                    if (fresh_oid, fresh_type) != (oid, comment_type):
                        raise APIError("评论区信息发生变化")

                    remaining = min(remaining, fresh_count - MAX_COMMENTS)
                    if remaining <= 0:
                        break

                    rpid = str(reply["rpid"])
                    child_count = max(
                        int(reply.get("rcount") or 0),
                        int(reply.get("count") or 0)
                    )
                    delete_comment(
                        oid, comment_type, rpid, csrf
                    )

                    if not DRY_RUN:
                        deleted_rpids.add(rpid)

                    # 将连带删除的回复计入本轮，以免计数缓存导致多删。
                    remaining -= 1 + child_count
                    time.sleep(DELETE_INTERVAL)
                    if remaining <= 0:
                        break

            consecutive_errors = 0
            time.sleep(CHECK_INTERVAL)

        except APIError as e:
            logging.error(f"{e}，停止运行")
            break

        except (requests.RequestException, ValueError) as e:
            consecutive_errors += 1

            logging.warning(
                f"请求异常：{type(e).__name__}"
            )

            if consecutive_errors >= 3:
                logging.error("连续异常，停止运行")
                break

            logging.info("等待 60 秒后重试")
            time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logging.info("已手动停止脚本")
    except Exception as e:
        logging.error(f"程序停止：{e}")
    finally:
        session.close()
