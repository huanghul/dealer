"""后台任务执行器：把耗时调用（如 LLM 请求）移出 UI 线程，避免窗口冻结。

用法：

    run_async(self, lambda: service.generate_llm(...), self._on_done)

- func 在全局线程池执行；on_done 由 Qt 信号带回 UI 线程调用。
- func 抛出的异常会作为结果对象传给 on_done（isinstance 判断 Exception）。
"""

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal, pyqtSlot


class _Signals(QObject):
    done = pyqtSignal(object)


class _Job(QRunnable):
    def __init__(self, func, signals):
        super().__init__()
        self._func = func
        self._signals = signals

    @pyqtSlot()
    def run(self):
        try:
            result = self._func()
        except Exception as exc:  # 后台任务边界：异常不回传会让 UI 永远停在等待态
            result = exc
        self._signals.done.emit(result)


def run_async(owner, func, on_done):
    """owner 用于挂住信号对象生命周期；返回信号对象便于测试持有。"""
    signals = _Signals(owner)
    signals.done.connect(on_done)
    QThreadPool.globalInstance().start(_Job(func, signals))
    return signals
