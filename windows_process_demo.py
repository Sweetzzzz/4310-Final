#!/usr/bin/env python3

import os
import sys
import time
import mmap
import tempfile
import statistics
import subprocess
import multiprocessing
import ctypes
from ctypes import wintypes

# windows api stuff
kernel32 = ctypes.windll.kernel32
genericRead = 0x80000000
genericWrite = 0x40000000
openExisting = 3
createAlways = 2
fileAttributeNormal = 0x80
memCommit = 0x1000
memReserve = 0x2000
pageReadWrite = 0x04
memRelease = 0x8000

# process creation
def testCreateProcess(num=50, iters=5):
    times = []
    # tried using time.time() first but perf_counter is better
    for _ in range(iters):
        # start timing
        start = time.perf_counter()
        procs = []
        for i in range(num):
            p = subprocess.Popen([sys.executable, '-c', 'import sys; sys.exit(0)'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(p)
        for p in procs:
            p.wait()
        end = time.perf_counter()
        times.append((end - start) / num * 1000)
    return times

def worker():
    pass  # empty worker

def testMultiprocessing(num=50, iters=5):
    multiprocessing.set_start_method('spawn', force=True)
    results = []
    # need to use spawn on windows
    for iteration in range(iters):
        t_start = time.perf_counter()
        proc_list = []
        for i in range(num):
            p = multiprocessing.Process(target=worker)
            p.start()
            proc_list.append(p)
        for proc in proc_list:
            proc.join()
        t_end = time.perf_counter()
        results.append((t_end - t_start) / num * 1000)
    return results

# file system tests
def testCreateFile(num=10000, iters=5):
    f = os.path.join(tempfile.gettempdir(), 'test.txt')
    # f = 'C:\\temp\\test.txt'  # tried this first
    with open(f, 'w') as file:
        file.write('test')
    
    all_times = []
    # test createfile syscall
    for iter_num in range(iters):
        start_time = time.perf_counter()
        total_time_for_iter = 0  # not really used but thought i needed it
        for i in range(num):
            h = kernel32.CreateFileW(f, genericRead, 0, None, openExisting, fileAttributeNormal, None)
            if h != -1:
                kernel32.CloseHandle(h)
            # h should always be valid but checking 
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        avg_per_call = (elapsed_time / num) * 1000
        all_times.append(avg_per_call)
    os.unlink(f)
    return all_times

def testReadWrite(num=1000, iters=5):
    f = os.path.join(tempfile.gettempdir(), 'test_rw.txt')
    data = b'x' * 4096
    bytes_written = wintypes.DWORD(0)
    bytes_read = wintypes.DWORD(0)
    times = []
    # buffer_size = 4096  # not used
    for iter_num in range(iters):
        h = kernel32.CreateFileW(f, genericRead | genericWrite, 0, None, createAlways, fileAttributeNormal, None)
        if h == -1:
            continue
        start = time.perf_counter()
        write_ops = 0
        read_ops = 0
        for i in range(num):
            kernel32.WriteFile(h, data, len(data), ctypes.byref(bytes_written), None)
            write_ops += 1
            kernel32.SetFilePointer(h, 0, None, 0)
            buf = (ctypes.c_char * len(data))()
            kernel32.ReadFile(h, buf, len(data), ctypes.byref(bytes_read), None)
            read_ops += 1
        end = time.perf_counter()
        # divide by 2 since we're doing read and write
        avg_time = (end - start) / (num * 2) * 1000
        times.append(avg_time)
        kernel32.CloseHandle(h)
        os.unlink(f)
    return times

def testStat(num=10000, iters=5):
    filepath = os.path.join(tempfile.gettempdir(), 'test_stat.txt')
    with open(filepath, 'w') as file:
        file.write('test')
    times = []
    for iter in range(iters):
        t0 = time.perf_counter()
        successful_calls = 0
        for i in range(num):
            result = kernel32.GetFileAttributesW(filepath)
            if result != 0xFFFFFFFF:  # INVALID_FILE_ATTRIBUTES
                successful_calls += 1
        t1 = time.perf_counter()
        # could divide by successful_calls but using num is fine
        times.append((t1 - t0) / num * 1000)
    os.unlink(filepath)
    return times

# memory 
def testVirtualAlloc(num=10000, iters=5):
    times = []
    for iter_idx in range(iters):
        start = time.perf_counter()
        total_ops = 0
        for i in range(num):
            addr = kernel32.VirtualAlloc(None, 4096, memCommit | memReserve, pageReadWrite)
            if addr:
                kernel32.VirtualFree(addr, 0, memRelease)
                total_ops += 1  # counting successful ops
            # else:  # this never happens
            #     print("failed")
        elapsed = time.perf_counter() - start
        times.append(elapsed / num * 1000)  # using num not total_ops but that's ok
    return times

def testMmap(num=1000, iters=5):
    f = os.path.join(tempfile.gettempdir(), 'test_mmap.txt')
    times = []
    for iteration in range(iters):
        # create file each time
        with open(f, 'wb') as file:
            file.write(b'0' * 1024 * 1024)
        
        start = time.perf_counter()
        for i in range(num):
            with open(f, 'r+b') as file:
                m = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_WRITE)
                m[0:100] = b'x' * 100
                m.close()
                # file closes automatically but being explicit
        end = time.perf_counter()
        # calculate per operation
        time_per_op = (end - start) / num * 1000
        times.append(time_per_op)
        os.unlink(f)
    return times

# device 
def testPipe(num=1000, iters=5):
    pipeAccessDuplex = 0x00000003
    pipeTypeByte = 0x00000000
    pipeWait = 0x00000000
    pipeUnlimited = 0xFF
    time_list = []
    for _ in range(iters):
        t0 = time.perf_counter()
        for i in range(num):
            name = f'\\\\.\\pipe\\test_{os.getpid()}_{time.time()}'
            h = kernel32.CreateNamedPipeW(name, pipeAccessDuplex, pipeTypeByte | pipeWait, pipeUnlimited, 4096, 4096, 0, None)
            if h != -1:
                kernel32.CloseHandle(h)
        t1 = time.perf_counter()
        time_list.append((t1 - t0) / num * 1000)
    return time_list

def testIoctl(num=10000, iters=5):
    f = os.path.join(tempfile.gettempdir(), 'test_ioctl.txt')
    with open(f, 'w') as file:
        file.write('test')
    fsctlGetCompression = 0x9003C  # win32 constant
    # had to look this up in docs
    times = []
    for iter in range(iters):
        h = kernel32.CreateFileW(f, genericRead, 0, None, openExisting, fileAttributeNormal, None)
        if h == -1:
            continue
        buf = (ctypes.c_char * 4)()
        ret = wintypes.DWORD(0)
        start = time.perf_counter()
        count = 0
        success_count = 0
        for i in range(num):
            res = kernel32.DeviceIoControl(h, fsctlGetCompression, None, 0, buf, 4, ctypes.byref(ret), None)
            if res:
                success_count += 1
            count += 1  # counting all calls
        end = time.perf_counter()
        if success_count > 0:
            # using success_count instead of count
            times.append((end - start) / success_count * 1000)
        kernel32.CloseHandle(h)
    os.unlink(f)
    return times if times else [0.0] * iters

def main():
    print("Windows System Call Benchmarks")
    print("=" * 60)
    print(f"Platform: {sys.platform}\n")
    
    print("PROCESS CONTROL")
    print("=" * 60)
    cp = testCreateProcess(50, 5)
    cp_mean = statistics.mean(cp)
    cp_std = statistics.stdev(cp)
    # print(f"Raw times: {cp}")  
    print(f"CreateProcess: {cp_mean:.4f} ms/call (±{cp_std:.4f})")
    mp = testMultiprocessing(50, 5)
    mp_avg = statistics.mean(mp)
    mp_dev = statistics.stdev(mp)
    print(f"multiprocessing spawn: {mp_avg:.4f} ms/call (±{mp_dev:.4f})")
    
    print("\nFILE SYSTEM")
    print("=" * 60)
    cf = testCreateFile(10000, 5)
    print(f"CreateFile+CloseHandle: {statistics.mean(cf):.4f} ms/call (±{statistics.stdev(cf):.4f})")
    rw = testReadWrite(1000, 5)
    print(f"ReadFile+WriteFile: {statistics.mean(rw):.4f} ms/call (±{statistics.stdev(rw):.4f})")
    st = testStat(10000, 5)
    print(f"GetFileAttributes: {statistics.mean(st):.4f} ms/call (±{statistics.stdev(st):.4f})")
    
    print("\nMEMORY MANAGEMENT")
    print("=" * 60)
    va = testVirtualAlloc(10000, 5)
    print(f"VirtualAlloc+VirtualFree: {statistics.mean(va):.4f} ms/call (±{statistics.stdev(va):.4f})")
    mm = testMmap(1000, 5)
    print(f"MapViewOfFile: {statistics.mean(mm):.4f} ms/call (±{statistics.stdev(mm):.4f})")
    
    print("\nDEVICE MANAGEMENT")
    print("=" * 60)
    pi = testPipe(1000, 5)
    print(f"CreateNamedPipe: {statistics.mean(pi):.4f} ms/call (±{statistics.stdev(pi):.4f})")
    io = testIoctl(10000, 5)
    print(f"DeviceIoControl: {statistics.mean(io):.4f} ms/call (±{statistics.stdev(io):.4f})")
    
    print("\nSUMMARY")
    print("=" * 60)
    print(f"CreateProcess: {cp_mean:.4f} ms/call")
    print(f"CreateFile: {statistics.mean(cf):.4f} ms/call")
    print(f"VirtualAlloc: {statistics.mean(va):.4f} ms/call")
    print(f"CreateNamedPipe: {statistics.mean(pi):.4f} ms/call")


if __name__ == "__main__":
    main()
