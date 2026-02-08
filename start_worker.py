#!/usr/bin/env python
"""
RQ Worker启动脚本
用于启动后台任务处理进程
"""
import sys
import os
from rq import Worker
from src.tasks.queue_config import (
    redis_conn,
    image_analysis_queue,
    answer_generation_queue,
    full_query_queue,
    check_redis_connection
)

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()


def ensure_chroma_server():
    """确保 ChromaDB 服务器运行"""
    import os
    import subprocess
    import time
    import requests
    import signal
    
    chroma_host = os.getenv("CHROMA_HOST")
    chroma_port = os.getenv("CHROMA_PORT", "8000")
    
    # 如果没有配置 HTTP 模式，跳过
    if not chroma_host:
        print("未配置 CHROMA_HOST，使用本地模式")
        return True
    
    print(f"\n检查 ChromaDB 服务器 ({chroma_host}:{chroma_port})...")
    
    # 检查服务器是否已运行且可访问
    try:
        # 尝试 v2 API（新版本）
        response = requests.get(f"http://{chroma_host}:{chroma_port}/api/v2/heartbeat", timeout=2)
        if response.status_code == 200:
            print("✓ ChromaDB 服务器已运行")
            return True
    except Exception:
        # 尝试 v1 API（旧版本）
        try:
            response = requests.get(f"http://{chroma_host}:{chroma_port}/api/v1/heartbeat", timeout=2)
            if response.status_code == 200:
                print("✓ ChromaDB 服务器已运行")
                return True
        except Exception:
            pass
    
    # 检查是否有僵尸进程占用端口
    print("检查是否有旧的 ChromaDB 进程...")
    try:
        result = subprocess.run(["pgrep", "-f", "chroma run"], capture_output=True, text=True)
        if result.returncode == 0:
            pids = result.stdout.strip().split('\n')
            print(f"发现旧的 ChromaDB 进程: {pids}")
            print("正在清理旧进程...")
            for pid in pids:
                try:
                    os.kill(int(pid), signal.SIGTERM)
                except Exception:
                    pass
            time.sleep(2)
    except Exception:
        pass
    
    # 服务器未运行，尝试启动
    print("ChromaDB 服务器未运行，正在启动...")
    
    # 查找 chroma 命令
    chroma_cmd = None
    if os.path.exists(".venv/bin/chroma"):
        chroma_cmd = ".venv/bin/chroma"
    else:
        # 尝试在 PATH 中查找
        try:
            result = subprocess.run(["which", "chroma"], capture_output=True, text=True)
            if result.returncode == 0:
                chroma_cmd = result.stdout.strip()
        except Exception:
            pass
    
    if not chroma_cmd:
        print("❌ 未找到 chroma 命令，请安装:")
        print("   uv pip install 'chromadb[server]'")
        return False
    
    # 启动 ChromaDB 服务器
    try:
        # 创建日志目录
        os.makedirs("logs", exist_ok=True)
        
        # 后台启动 ChromaDB
        log_file = open("logs/chroma.log", "a")
        subprocess.Popen(
            [chroma_cmd, "run", "--host", chroma_host, "--port", chroma_port, "--path", "./chroma_db"],
            stdout=log_file,
            stderr=log_file,
            start_new_session=True  # 独立进程组，不受父进程影响
        )
        
        print(f"等待 ChromaDB 服务器启动...")
        
        # 等待服务器启动（最多 30 秒）
        for i in range(30):
            time.sleep(1)
            try:
                # 尝试 v2 API
                response = requests.get(f"http://{chroma_host}:{chroma_port}/api/v2/heartbeat", timeout=2)
                if response.status_code == 200:
                    print(f"✓ ChromaDB 服务器启动成功")
                    return True
            except Exception:
                # 尝试 v1 API
                try:
                    response = requests.get(f"http://{chroma_host}:{chroma_port}/api/v1/heartbeat", timeout=2)
                    if response.status_code == 200:
                        print(f"✓ ChromaDB 服务器启动成功")
                        return True
                except Exception:
                    continue
        
        print("❌ ChromaDB 服务器启动超时")
        print("   查看日志: tail -f logs/chroma.log")
        return False
        
    except Exception as e:
        print(f"❌ 启动 ChromaDB 服务器失败: {e}")
        return False


def main(num_workers=10):
    """启动多个Worker进程"""
    # 检查Redis连接
    if not check_redis_connection():
        print("错误: 无法连接到Redis，请确保Redis服务已启动")
        print("启动Redis: redis-server")
        sys.exit(1)
    
    # 确保 ChromaDB 服务器运行
    if not ensure_chroma_server():
        print("\n警告: ChromaDB 服务器未运行")
        print("Worker 将继续启动，但任务可能失败")
        print("请手动启动 ChromaDB 或检查配置")
    
    print("=" * 60)
    print(f"RQ Worker 启动中... (启动 {num_workers} 个进程)")
    print("=" * 60)
    print(f"监听队列:")
    print(f"  - image_analysis (图片分析)")
    print(f"  - answer_generation (答案生成)")
    print(f"  - full_query (完整查询)")
    print("=" * 60)
    
    # 🚀 预加载RAG系统模型（避免第一次任务时加载）
    print("\n🔄 预加载RAG系统模型...")
    print("  这可能需要几秒钟，请稍候...")
    
    # 等待 ChromaDB 服务器启动
    import time
    import os
    max_retries = 10
    retry_delay = 2
    
    # 检查是否使用 HTTP 模式
    chroma_host = os.getenv("CHROMA_HOST")
    if chroma_host:
        print(f"  检测到 HTTP 模式，等待 ChromaDB 服务器 ({chroma_host})...")
        
        for i in range(max_retries):
            try:
                import requests
                chroma_port = os.getenv("CHROMA_PORT", "8000")
                response = requests.get(f"http://{chroma_host}:{chroma_port}/api/v1/heartbeat", timeout=2)
                if response.status_code == 200:
                    print(f"  ✓ ChromaDB 服务器已就绪")
                    break
            except Exception:
                if i < max_retries - 1:
                    print(f"  等待 ChromaDB 服务器... ({i+1}/{max_retries})")
                    time.sleep(retry_delay)
                else:
                    print(f"  ⚠ ChromaDB 服务器未响应，将在任务时重试")
    
    try:
        start_time = time.time()
        
        from src.tasks.image_tasks import get_rag_system
        rag = get_rag_system()
        
        elapsed = time.time() - start_time
        print(f"✓ RAG系统预加载完成！耗时: {elapsed:.2f}秒")
        print("  - 所有模型已加载到内存")
        print("  - 后续任务将直接使用已加载的模型")
        print("  - 第一个请求不再需要等待模型加载")
    except Exception as e:
        print(f"⚠ RAG系统预加载失败: {e}")
        print("  Worker将在第一次任务时加载模型")
        # 不打印完整堆栈，避免日志过长
        # import traceback
        # traceback.print_exc()
    
    print("=" * 60)
    print("✓ Worker已就绪，等待任务...")
    print("按 Ctrl+C 停止所有Worker")
    print("=" * 60)
    
    # 启动多个Worker进程
    import socket
    import multiprocessing
    
    def start_single_worker(worker_id):
        """启动单个Worker进程"""
        worker_name = f"rag-worker-{socket.gethostname()}-{worker_id}-{int(time.time())}"
        
        worker = Worker(
            queues=[image_analysis_queue, answer_generation_queue, full_query_queue],
            connection=redis_conn,
            name=worker_name
        )
        
        print(f"\n[Worker-{worker_id}] 启动: {worker_name}")
        
        # 启动Worker
        worker.work(with_scheduler=True)
    
    # 创建多个Worker进程
    processes = []
    for i in range(num_workers):
        p = multiprocessing.Process(target=start_single_worker, args=(i+1,))
        p.start()
        processes.append(p)
        print(f"✓ Worker进程 {i+1}/{num_workers} 已启动 (PID: {p.pid})")
    
    # 等待所有进程
    try:
        for p in processes:
            p.join()
    except KeyboardInterrupt:
        print("\n\n正在停止所有Worker进程...")
        for p in processes:
            p.terminate()
        for p in processes:
            p.join()
        print("✓ 所有Worker已停止")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='启动RQ Worker进程')
    parser.add_argument('--workers', type=int, default=10, help='Worker进程数量 (默认: 10)')
    args = parser.parse_args()
    
    main(num_workers=args.workers)
