"""服务层统一返回约定（SPEC 第 6 节 API 契约）。

服务层不向上抛业务异常，而是返回 Ok 或 Err，由界面层决定如何提示。
"""


class Ok:
    __slots__ = ("value", "extra")

    ok = True

    def __init__(self, value=None, extra=None):
        self.value = value
        # 附加信息通道：不破坏既有调用方对 value 的约定（如重复文件清单）
        self.extra = extra

    def __repr__(self):
        return "Ok(%r)" % (self.value,)


class Err:
    __slots__ = ("code", "message")

    ok = False

    def __init__(self, code, message):
        self.code = code
        self.message = message

    def __repr__(self):
        return "Err(%r, %r)" % (self.code, self.message)
