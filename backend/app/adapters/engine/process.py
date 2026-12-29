"""Process ownership for the platform's single managed engine invocation."""
import json
import os
import signal
import subprocess
import time

PLATFORM = os.name


def posix_identity(pid: int):
    result = subprocess.run(["ps", "-p", str(pid), "-o", "lstart=", "-o", "pgid=", "-o", "command="],
                            capture_output=True, text=True, timeout=3, env={**os.environ, "LC_ALL": "C"})
    if result.returncode == 1 and not result.stdout.strip():
        return None
    result.check_returncode()
    parts = result.stdout.strip().split(maxsplit=6)
    if len(parts) != 7:
        raise OSError("无法确认进程身份")
    return {"start": " ".join(parts[:5]), "group": int(parts[5]), "command": parts[6]}


def group_active(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    result = subprocess.run(["ps", "-axo", "pgid=,stat="], capture_output=True, text=True, timeout=3)
    result.check_returncode()
    return any(int(parts[0]) == group and not parts[1].startswith("Z")
               for line in result.stdout.splitlines() if len(parts := line.split()) >= 2)


if PLATFORM == "nt":
    import ctypes
    from ctypes import wintypes as w

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.OpenJobObjectW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    kernel.OpenJobObjectW.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
    kernel.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.GetProcessTimes.argtypes = [w.HANDLE, ctypes.POINTER(w.FILETIME), ctypes.POINTER(w.FILETIME),
                                     ctypes.POINTER(w.FILETIME), ctypes.POINTER(w.FILETIME)]
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE

    class BasicLimit(ctypes.Structure):
        _fields_ = [("per_process", ctypes.c_longlong), ("per_job", ctypes.c_longlong),
                    ("flags", w.DWORD), ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t),
                    ("active_limit", w.DWORD), ("affinity", ctypes.c_size_t), ("priority", w.DWORD),
                    ("scheduling", w.DWORD)]

    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in ("read", "write", "other", "read_bytes", "write_bytes", "other_bytes")]

    class ExtendedLimit(ctypes.Structure):
        _fields_ = [("basic", BasicLimit), ("io", IO), ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

    class Accounting(ctypes.Structure):
        _fields_ = [("user_time", ctypes.c_longlong), ("kernel_time", ctypes.c_longlong),
                    ("period_user", ctypes.c_longlong), ("period_kernel", ctypes.c_longlong),
                    ("faults", w.DWORD), ("total", w.DWORD), ("active", w.DWORD), ("terminated", w.DWORD)]

    def checked(value):
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    class WindowsJob:
        def __init__(self, name, process=None):
            if process is None:
                self.handle = kernel.OpenJobObjectW(0x0004 | 0x0008, False, name)
            else:
                self.handle = checked(kernel.CreateJobObjectW(None, name))
                try:
                    limit = ExtendedLimit()
                    limit.basic.flags = 0x2000  # KILL_ON_JOB_CLOSE
                    checked(kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limit), ctypes.sizeof(limit)))
                    checked(kernel.AssignProcessToJobObject(self.handle, int(process._handle)))
                except BaseException:
                    self.close()
                    raise

        def active(self):
            if not self.handle:
                return False
            info = Accounting()
            checked(kernel.QueryInformationJobObject(self.handle, 1, ctypes.byref(info), ctypes.sizeof(info), None))
            return bool(info.active)

        def terminate(self):
            if self.handle:
                checked(kernel.TerminateJobObject(self.handle, 2))

        def close(self):
            if self.handle:
                kernel.CloseHandle(self.handle)
                self.handle = None

    def windows_start(pid):
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return None
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            creation, exit_time, system, user = (w.FILETIME() for _ in range(4))
            checked(kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time),
                                           ctypes.byref(system), ctypes.byref(user)))
            return (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        finally:
            kernel.CloseHandle(handle)


class ManagedProcess:
    def __init__(self, command, cwd, env, identifier, *, capture=False):
        self.identifier = identifier
        self.job = None
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                        stderr=subprocess.PIPE if capture else subprocess.DEVNULL,
                                        start_new_session=PLATFORM != "nt")
        try:
            pid = self.process.pid
            if PLATFORM == "nt":
                name = f"Local\\TestPilot-{identifier}"
                self.job = WindowsJob(name, self.process)
                self.identity = {"pid": pid, "start": windows_start(pid), "job": name, "platform": "nt"}
            else:
                info = posix_identity(pid)
                if not info or info["group"] != pid or identifier not in info["command"]:
                    raise OSError("无法确认执行进程身份")
                self.identity = {"pid": pid, "start": info["start"], "group": pid, "platform": "posix"}
        except BaseException:
            self.process.kill()
            self.process.wait()
            if self.job:
                self.job.close()
            self.process.stdin.close()
            raise

    def permit(self):
        if getattr(self, "selection", None):
            payload = json.dumps(self.selection, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"
            if len(payload) > 1_048_576:
                raise ValueError("回归清单过长")
            self.process.stdin.write(payload)
        self.process.stdin.write(f"START {self.identifier}\n".encode())
        self.process.stdin.flush()

    def send_goal(self, event):
        payload = json.dumps(event, ensure_ascii=False, separators=(",",":")).encode() + b"\n"
        if len(payload) > 230000:
            raise ValueError("探索事件过大")
        self.process.stdin.write(payload)
        self.process.stdin.flush()

    def poll(self):
        return self.process.poll()

    def stopped(self):
        self.process.poll()
        if self.job:
            return not self.job.active()
        info = posix_identity(self.process.pid)
        if info and info["group"] == self.identity["group"] and info["start"] != self.identity["start"]:
            return True
        return not group_active(self.identity["group"])

    def terminate(self):
        if self.stopped():
            return True
        if self.job:
            self.job.terminate()
        else:
            try:
                os.killpg(self.identity["group"], signal.SIGTERM)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.stopped():
                return True
            time.sleep(.1)
        if not self.job:
            try:
                os.killpg(self.identity["group"], signal.SIGKILL)
            except ProcessLookupError:
                pass
        return self.stopped()

    def close(self):
        self.process.stdin.close()
        if self.job:
            self.job.close()


def recover_stopped(identity: str | None, identifier: str) -> bool:
    """Stop a verifiably owned prior process, or report that recovery is still pending."""
    if not identity:
        # No permit could have been sent before recording the identity.
        return True
    value = json.loads(identity)
    if "agent" in value and not recover_stopped(json.dumps(value["agent"]), identifier + "-agent"):
        return False
    pid = value["pid"]
    if PLATFORM == "nt" and value["platform"] == "nt":
        name = f"Local\\TestPilot-{identifier}"
        if name != value["job"]:
            return False
        job = WindowsJob(name)
        try:
            if not job.handle:
                return windows_start(pid) != value["start"]
            if windows_start(pid) == value["start"]:
                job.terminate()
            return not job.active()
        finally:
            job.close()
    if PLATFORM != "nt" and value["platform"] == "posix" and value["group"] == pid:
        info = posix_identity(pid)
        if info and info["start"] == value["start"] and info["group"] == pid and identifier in info["command"]:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        elif info and info["group"] == pid and info["start"] != value["start"]:
            # A new group leader cannot coexist with the original process group.
            return True
        return not group_active(pid)
    return False
