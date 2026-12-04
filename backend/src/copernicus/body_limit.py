"""请求体大小上限。

FastAPI 的表单接口在端点函数执行之前，multipart 解析器就已经把整个请求体收完（超过 1 MB 的部分
落到临时文件），在端点里再判断大小已经晚了。``body_limited`` 生成的路由类在路由层包住接收端：
先看声明长度，再对流式请求体边收边计数，超过上限立即以 413 结束，剩余部分不再读取。
"""

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException


def _too_large(max_bytes: int) -> HTTPException:
    return HTTPException(status_code=413, detail=f"Request body too large (max {max_bytes} bytes)")


class _BodyTooLarge(Exception):
    """接收端计数超限时在 receive 里抛出；由路由处理器换成对外的 413。"""


def _declared_length(request: Request) -> int | None:
    """Content-Length 的字节数；缺失或不是数字时返回 None，交给流式计数兜底。"""
    raw = request.headers.get("content-length")
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


class BodySizeLimitedRoute(APIRoute):
    """请求体不超过 ``max_body_bytes`` 的路由，超过时返回 413，端点函数不会执行。"""

    max_body_bytes: int

    def get_route_handler(self):
        max_bytes = self.max_body_bytes
        original = super().get_route_handler()

        async def limited(request: Request) -> Response:
            declared = _declared_length(request)
            if declared is not None and declared > max_bytes:
                raise _too_large(max_bytes)

            received = 0
            original_receive = request._receive

            async def counting_receive():
                nonlocal received
                message = await original_receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > max_bytes:
                        raise _BodyTooLarge
                return message

            request._receive = counting_receive
            try:
                return await original(request)
            except _BodyTooLarge:
                raise _too_large(max_bytes) from None
            # FastAPI 包请求体解析错误时抛的是 Starlette 基类，所以这里要接基类
            except StarletteHTTPException as exc:
                # multipart 解析会把读取过程中的异常层层包成 400；只要起因是超限，就还原成 413
                cause: BaseException | None = exc
                while cause is not None:
                    if isinstance(cause, _BodyTooLarge):
                        raise _too_large(max_bytes) from None
                    cause = cause.__cause__ or cause.__context__
                raise

        return limited


def body_limited(max_bytes: int) -> type[BodySizeLimitedRoute]:
    """生成请求体上限为 ``max_bytes`` 的路由类，作为 ``APIRouter(route_class=...)`` 使用。"""
    return type("BodySizeLimitedRoute", (BodySizeLimitedRoute,), {"max_body_bytes": max_bytes})


async def read_body_limited(request: Request, max_bytes: int) -> bytes:
    """边收边计数地读完请求体；超过 ``max_bytes`` 立即抛出 413，不把超限部分读进内存。

    声明了 Content-Length 且已超限时，一个字节都不读。
    """
    declared = _declared_length(request)
    if declared is not None and declared > max_bytes:
        raise _too_large(max_bytes)
    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > max_bytes:
            raise _too_large(max_bytes)
        chunks.append(chunk)
    return b"".join(chunks)
