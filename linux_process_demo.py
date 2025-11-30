#!/usr/bin/env python3

import os
import sys
import time
import mmap
import fcntl
import struct
import statistics
import tempfile

# process stuff
def benchmarkFork(num=1000, iters=5):
    times = []
    # benchmark fork syscall
    for _ in range(iters):
        start = time.perf_counter()
        children = []
        for i in range(num):
            pid = os.fork()
            if pid == 0:
                os._exit(0)
            else:
                children.append(pid)
        for pid in children:
            os.waitpid(pid, 0)
        end = time.perf_counter()
        times.append((end - start) / num * 1000)
    return times

def benchmarkForkExec(num=100, iters=5):
    scriptContent = 'import sys; sys.exit(0)'  
    # scriptContent = 'print("test"); sys.exit(0)'  
    
    times = []
    for iteration in range(iters):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            scriptPath = f.name
            f.write(scriptContent)
        os.chmod(scriptPath, 0o755)
        
        start = time.perf_counter()
        children = []
        processes_created = 0
        for i in range(num):
            pid = os.fork()
            if pid == 0:
                os.execvp('python3', ['python3', scriptPath])
            else:
                children.append(pid)
                processes_created += 1
        for pid in children:
            os.waitpid(pid, 0)
        end = time.perf_counter()
        times.append((end - start) / num * 1000)
        # processes_created should equal num but not using it
        
        os.unlink(scriptPath)
    
    return times

# file system
def benchmarkOpenClose(num=10000, iters=5):
    test_file = '/tmp/syscall_test_open.txt'
    
    with open(test_file, 'w') as f:
        f.write('test' * 100)
    
    times = []
    for iter in range(iters):
        start = time.perf_counter()
        for i in range(num):
            fd = os.open(test_file, os.O_RDONLY)
            os.close(fd)
        elapsed = time.perf_counter() - start
        times.append(elapsed / num * 1000)
        # iter variable not really used but whatever
    
    os.unlink(test_file)
    return times

def benchmarkReadWrite(num=1000, iters=5):
    testFile = '/tmp/syscall_test_rw.txt'
    data = b'x' * 4096  # 4k buffer
    
    times = []
    for iteration in range(iters):
        fd = os.open(testFile, os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o644)
        
        start = time.perf_counter()
        write_count = 0
        read_count = 0
        for i in range(num):
            os.write(fd, data)
            write_count += 1
            os.lseek(fd, 0, os.SEEK_SET)
            os.read(fd, len(data))
            read_count += 1
        total_time = time.perf_counter() - start
        
        os.close(fd)
        # average of read and write
        times.append(total_time / (num * 2) * 1000)
        # write_count and read_count are same as num but whatever
        
        os.unlink(testFile)
    
    return times

def benchmarkStat(num=10000, iters=5):
    filename = '/tmp/syscall_test_stat.txt'
    with open(filename, 'w') as f:
        f.write('test')
    
    results = []
    # stat syscall test
    for iteration in range(iters):
        t0 = time.perf_counter()
        for i in range(num):
            os.stat(filename)
        t1 = time.perf_counter()
        results.append((t1 - t0) / num * 1000)
    
    os.unlink(filename)
    return results

# memory
def benchmarkMmap(num=1000, iters=5):
    testFile = '/tmp/syscall_test_mmap.txt'
    file_size = 1024 * 1024
    
    times = []
    for iter_count in range(iters):
        # create file
        with open(testFile, 'wb') as f:
            f.write(b'0' * file_size)
        
        t_start = time.perf_counter()
        for i in range(num):
            with open(testFile, 'r+b') as f:
                mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_WRITE)
                mm[0:100] = b'x' * 100
                mm.close()
                # could reuse file handle but this is simpler
        t_end = time.perf_counter()
        
        elapsed_total = t_end - t_start
        avg_per_operation = elapsed_total / num * 1000
        times.append(avg_per_operation)
        
        os.unlink(testFile)
    
    return times

# device
def benchmarkPipe(num=1000, iters=5):
    data = b'x' * 64
    
    result_times = []
    # pipe creation benchmark
    for iter_num in range(iters):
        start = time.perf_counter()
        operations = 0
        for i in range(num):
            r, w = os.pipe()
            os.write(w, data)
            os.read(r, len(data))
            os.close(r)
            os.close(w)
            operations += 1  
        end = time.perf_counter()
        result_times.append((end - start) / num * 1000)
    return result_times

def benchmarkIoctl(num=10000, iters=5):
    times = []
    fionread = 0x541B  # linux constant
    # had trouble finding the right constant at first
    
    for iter_num in range(iters):
        r, w = os.pipe()
        os.write(w, b'x' * 100)
        os.close(w)
        
        start = time.perf_counter()
        count = 0
        successful = 0
        for i in range(num):
            buf = struct.pack('i', 0)
            try:
                fcntl.ioctl(r, fionread, buf)
                successful += 1
            except:
                pass  # shouldn't happen but being safe
            count += 1
        end = time.perf_counter()
        
        if count > 0:
            # using count not successful but close enough
            times.append((end - start) / count * 1000)
        
        os.close(r)
    
    return times if times else [0.0] * iters

def main():
    if sys.platform == 'win32':
        print("ERROR: This script is for Linux/Unix only")
        return
    
    print("Linux System Call Benchmarks by Category")
    print("=" * 70)
    print(f"Platform: {sys.platform}\n")
    
    iters = 5
    
    print("=" * 70)
    print("PROCESS CONTROL")
    print("=" * 70)
    
    print("Testing fork()...")
    forkTimes = benchmarkFork(1000, iters)
    avg = statistics.mean(forkTimes)
    std = statistics.stdev(forkTimes)
    # print(f"Debug: {forkTimes}") 
    print(f"  fork(): {avg:.4f} ms/call (±{std:.4f})")
    
    print("Testing fork()+exec()...")
    forkExecTimes = benchmarkForkExec(50, iters)
    fe_mean = statistics.mean(forkExecTimes)
    fe_std = statistics.stdev(forkExecTimes)
    print(f"  fork()+exec(): {fe_mean:.4f} ms/call (±{fe_std:.4f})")
    
    print("\n" + "=" * 70)
    print("FILE SYSTEM OPERATIONS")
    print("=" * 70)
    
    print("Testing open()+close()...")
    openTimes = benchmarkOpenClose(10000, iters)
    print(f"  open()+close(): {statistics.mean(openTimes):.4f} ms/call (±{statistics.stdev(openTimes):.4f})")
    
    print("Testing read()+write()...")
    rwTimes = benchmarkReadWrite(1000, iters)
    print(f"  read()+write(): {statistics.mean(rwTimes):.4f} ms/call (±{statistics.stdev(rwTimes):.4f})")
    
    print("Testing stat()...")
    statTimes = benchmarkStat(10000, iters)
    print(f"  stat(): {statistics.mean(statTimes):.4f} ms/call (±{statistics.stdev(statTimes):.4f})")
    
    print("\n" + "=" * 70)
    print("MEMORY MANAGEMENT")
    print("=" * 70)
    
    print("Testing mmap()...")
    mmapTimes = benchmarkMmap(1000, iters)
    print(f"  mmap(): {statistics.mean(mmapTimes):.4f} ms/call (±{statistics.stdev(mmapTimes):.4f})")
    
    print("\n" + "=" * 70)
    print("DEVICE MANAGEMENT")
    print("=" * 70)
    
    print("Testing pipe()...")
    pipeTimes = benchmarkPipe(1000, iters)
    print(f"  pipe(): {statistics.mean(pipeTimes):.4f} ms/call (±{statistics.stdev(pipeTimes):.4f})")
    
    print("Testing ioctl()...")
    ioctlTimes = benchmarkIoctl(10000, iters)
    print(f"  ioctl(): {statistics.mean(ioctlTimes):.4f} ms/call (±{statistics.stdev(ioctlTimes):.4f})")
    
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print("\nProcess Control:")
    print(f"  fork():         {avg:.4f} ms/call")
    print(f"  fork()+exec():  {fe_mean:.4f} ms/call")
    print("\nFile System:")
    print(f"  open()+close(): {statistics.mean(openTimes):.4f} ms/call")
    print(f"  read()+write(): {statistics.mean(rwTimes):.4f} ms/call")
    print(f"  stat():         {statistics.mean(statTimes):.4f} ms/call")
    print("\nMemory Management:")
    print(f"  mmap():         {statistics.mean(mmapTimes):.4f} ms/call")
    print("\nDevice Management:")
    print(f"  pipe():         {statistics.mean(pipeTimes):.4f} ms/call")
    print(f"  ioctl():        {statistics.mean(ioctlTimes):.4f} ms/call")

if __name__ == "__main__":
    main()
