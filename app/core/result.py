"""服务层统一返回约定（SPEC 第 6 节 API 契约）。

服务层不向上抛业务异常，而是返回 Ok 或 Err，由界面层决定如何提示。
"""


class Ok:
    __slots__ = ("value",)

    ok = True

    def __init__(self, value=None):
        self.value = value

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
