"""Optional request instrumentation for the disposable load fixture only."""

from functools import partial
from time import perf_counter_ns, thread_time_ns


def measure(app, connection, environ, start_response):
    """Time the request up to start_response, without retaining SQL or request data."""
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
        return start_response(status, [*headers, ("X-Drill-WSGI", value)], exc_info)

    with connection.execute_wrapper(execute_query):
        return app(environ, respond)


def create_app():
    from django.db import connection

    from config.wsgi import application as portal

    return partial(measure, portal, connection)
