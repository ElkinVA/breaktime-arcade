"""Optional request instrumentation for the disposable load fixture only."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import local
from time import perf_counter_ns, thread_time_ns

from gunicorn.workers.gthread import ThreadWorker

_dispatch = local()


class TimedPool(ThreadPoolExecutor):
    """Time one handoff per request on the fixture's HTTP/1.1 upstream."""

    def submit(self, fn, /, *args, **kwargs):
        submitted = perf_counter_ns()

        def run():
            started = perf_counter_ns()
            _dispatch.clock = (submitted, started)
            try:
                return fn(*args, **kwargs)
            finally:
                del _dispatch.clock

        return super().submit(run)


class TimedWorker(ThreadWorker):
    def get_thread_pool(self):
        return TimedPool(max_workers=self.cfg.threads)


def measure(app, connection, environ, start_response):
    """Time the request up to start_response, without retaining SQL or request data."""
    submitted, started = _dispatch.clock
    before = perf_counter_ns()
    cpu_start = thread_time_ns()
    sql_ns = 0
    calls = 0

    def execute_query(execute, sql, params, many, context):
        nonlocal sql_ns, calls
        start = perf_counter_ns()
        try:
            return execute(sql, params, many, context)
        finally:
            sql_ns += perf_counter_ns() - start
            calls += 1

    def respond(status, headers, exc_info=None):
        cpu = thread_time_ns() - cpu_start
        wall = perf_counter_ns() - before
        value = f"{wall // 1000}:{cpu // 1000}:{sql_ns // 1000}:{calls}"
        value += f":{(started - submitted) // 1000}:{(before - started) // 1000}"
        return start_response(status, [*headers, ("X-Drill-WSGI", value)], exc_info)

    with connection.execute_wrapper(execute_query):
        return app(environ, respond)


def create_app():
    from django.db import connection

    from config.wsgi import application as portal

    return partial(measure, portal, connection)
