"""Tests for stack trace parsers."""

from forge.stacktrace.parsers.cloudwatch_trace import parse_cloudwatch_log
from forge.stacktrace.parsers.cpp_trace import parse_cpp_stacktrace
from forge.stacktrace.parsers.csharp_trace import parse_csharp_stacktrace
from forge.stacktrace.parsers.go_trace import parse_go_stacktrace
from forge.stacktrace.parsers.java_trace import parse_java_stacktrace
from forge.stacktrace.parsers.javascript_trace import parse_js_stacktrace
from forge.stacktrace.parsers.python_trace import parse_python_traceback
from forge.stacktrace.parsers.rust_trace import parse_rust_stacktrace


# --- Python traceback parser ---

def test_python_traceback():
    text = '''Traceback (most recent call last):
  File "app/main.py", line 42, in handle_request
    result = process(data)
  File "app/processor.py", line 15, in process
    return transform(data)
ValueError: invalid data'''

    frames = parse_python_traceback(text)
    assert len(frames) == 2
    assert frames[0].file_path == "app/main.py"
    assert frames[0].line_number == 42
    assert frames[0].function_name == "handle_request"
    assert frames[1].file_path == "app/processor.py"
    assert frames[1].line_number == 15


def test_python_traceback_no_function():
    text = '  File "script.py", line 1'
    frames = parse_python_traceback(text)
    assert len(frames) == 1
    assert frames[0].function_name is None


def test_python_traceback_empty():
    frames = parse_python_traceback("No traceback here")
    assert len(frames) == 0


# --- JavaScript stack trace parser ---

def test_js_stacktrace():
    text = '''Error: Something went wrong
    at processData (/app/src/handler.js:42:13)
    at /app/src/routes.js:15:5
    at Layer.handle (node_modules/express/lib/router/layer.js:95:5)'''

    frames = parse_js_stacktrace(text)
    # Should skip node_modules
    assert len(frames) == 2
    assert frames[0].file_path == "/app/src/handler.js"
    assert frames[0].line_number == 42
    assert frames[0].function_name == "processData"
    assert frames[1].file_path == "/app/src/routes.js"
    assert frames[1].line_number == 15


def test_js_stacktrace_skips_node_internals():
    text = "    at Module._compile (node:internal/modules/cjs/loader:1155:14)"
    frames = parse_js_stacktrace(text)
    assert len(frames) == 0


# --- Java stack trace parser ---

def test_java_stacktrace():
    text = '''java.lang.NullPointerException
    at com.example.service.UserService.findUser(UserService.java:42)
    at com.example.controller.UserController.getUser(UserController.java:28)
    at java.base/java.lang.Thread.run(Thread.java:829)'''

    frames = parse_java_stacktrace(text)
    # Should skip java.* internals
    assert len(frames) == 2
    assert frames[0].file_path == "UserService.java"
    assert frames[0].line_number == 42
    assert "UserService.findUser" in frames[0].function_name
    assert frames[1].file_path == "UserController.java"


# --- CloudWatch log parser ---

def test_cloudwatch_lambda_stacktrace():
    text = '''{
        "errorMessage": "name 'foo' is not defined",
        "errorType": "NameError",
        "stackTrace": [
            "  File \\"/var/task/handler.py\\", line 10, in lambda_handler",
            "    foo()"
        ]
    }'''

    frames = parse_cloudwatch_log(text)
    assert len(frames) >= 1
    assert frames[0].file_path == "/var/task/handler.py"
    assert frames[0].line_number == 10


def test_cloudwatch_message_with_traceback():
    text = '{"message": "Error: File \\"app/main.py\\", line 42, in handle"}'
    frames = parse_cloudwatch_log(text)
    assert len(frames) >= 1
    assert frames[0].line_number == 42


def test_cloudwatch_line_delimited():
    text = '''{"message": "normal log line"}
{"message": "File \\"api/views.py\\", line 100, in get"}
{"message": "another normal line"}'''

    frames = parse_cloudwatch_log(text)
    assert len(frames) >= 1
    assert frames[0].file_path == "api/views.py"


def test_cloudwatch_empty():
    frames = parse_cloudwatch_log("not json at all")
    assert len(frames) == 0


# --- C# stack trace parser ---

def test_csharp_stacktrace():
    text = '''System.NullReferenceException: Object reference not set
   at MyApp.Services.UserService.GetUser(Int32 id) in C:\\Projects\\MyApp\\Services\\UserService.cs:line 42
   at MyApp.Controllers.UserController.Get(Int32 id) in C:\\Projects\\MyApp\\Controllers\\UserController.cs:line 18
   at System.Web.Mvc.ControllerActionInvoker.InvokeAction()'''

    frames = parse_csharp_stacktrace(text)
    assert len(frames) == 2
    assert "UserService.cs" in frames[0].file_path
    assert frames[0].line_number == 42
    assert "UserService.GetUser" in frames[0].function_name
    assert "UserController.cs" in frames[1].file_path
    assert frames[1].line_number == 18


def test_csharp_skips_system_frames():
    text = "   at System.Runtime.CompilerServices.TaskAwaiter.HandleNonSuccessAndDebuggerNotification() in /_/src/System.Private.CoreLib/shared/System/Runtime/CompilerServices/TaskAwaiter.cs:line 99"
    frames = parse_csharp_stacktrace(text)
    assert len(frames) == 0


# --- C/C++ stack trace parser ---

def test_cpp_gdb_backtrace():
    text = '''#0  crash_func (arg=42) at /home/user/project/src/main.cpp:42
#1  0x00007fff in caller_func () at /home/user/project/src/handler.cpp:15
#2  0x00007fff in main () at /home/user/project/src/main.cpp:100'''

    frames = parse_cpp_stacktrace(text)
    assert len(frames) == 3
    assert frames[0].file_path == "/home/user/project/src/main.cpp"
    assert frames[0].line_number == 42
    assert frames[0].function_name == "crash_func"


def test_cpp_asan_output():
    text = '''==12345==ERROR: AddressSanitizer: heap-buffer-overflow
    #0 0x55a3b4 in process_data /app/src/processor.cpp:42:13
    #1 0x55a3b4 in main /app/src/main.cpp:15:5'''

    frames = parse_cpp_stacktrace(text)
    assert len(frames) == 2
    assert frames[0].file_path == "/app/src/processor.cpp"
    assert frames[0].line_number == 42
    assert frames[0].function_name == "process_data"


def test_cpp_generic_file_line():
    text = '''src/utils.cpp:42:13: error: use of undeclared identifier 'foo'
src/main.c:10:5: warning: unused variable 'x' '''

    frames = parse_cpp_stacktrace(text)
    assert len(frames) == 2
    assert frames[0].file_path == "src/utils.cpp"
    assert frames[0].line_number == 42


# --- Go stack trace parser ---

def test_go_panic_stacktrace():
    text = '''goroutine 1 [running]:
main.handler(0xc000010000)
\t/app/main.go:42 +0x1a3
main.main()
\t/app/main.go:15 +0x85
'''

    frames = parse_go_stacktrace(text)
    assert len(frames) == 2
    assert frames[0].file_path == "/app/main.go"
    assert frames[0].line_number == 42
    assert frames[1].file_path == "/app/main.go"
    assert frames[1].line_number == 15


def test_go_skips_stdlib():
    text = '''net/http.HandlerFunc.ServeHTTP(...)
\t/usr/local/go/src/net/http/server.go:2109 +0x43
'''

    frames = parse_go_stacktrace(text)
    assert len(frames) == 0


# --- Rust stack trace parser ---

def test_rust_backtrace():
    text = '''thread 'main' panicked at 'index out of bounds'
stack backtrace:
   0: my_crate::module::function
             at ./src/main.rs:42:5
   1: my_crate::handler::process
             at ./src/handler.rs:15:13
   2: std::rt::lang_start_internal
             at /rustc/abc123/library/std/src/rt.rs:148:20'''

    frames = parse_rust_stacktrace(text)
    # Should skip /rustc/ paths
    assert len(frames) == 2
    assert frames[0].file_path == "./src/main.rs"
    assert frames[0].line_number == 42
    assert frames[1].file_path == "./src/handler.rs"
    assert frames[1].line_number == 15
