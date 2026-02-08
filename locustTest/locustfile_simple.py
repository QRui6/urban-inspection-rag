"""
简化版并发测试 - 测试多用户同时使用系统
流程: 分析图片 → 立即生成回答
"""
import json
import time
import random
from locust import HttpUser, SequentialTaskSet, task, between, events


# 测试数据
class TestData:
    test_images = []  # 存储多张图片
    
    @classmethod
    def load_images(cls):
        """加载所有测试图片"""
        import os
        import glob
        
        # 支持多种图片文件格式
        image_files = []
        
        # 查找所有测试图片文件（支持在不同目录运行）
        patterns = [
            'test_image*.txt',              # 当前目录（在locustTest/下运行）
            'images/*.txt',                 # 当前目录的images/（在locustTest/下运行）
            'locustTest/test_image*.txt',   # 项目根目录运行
            'locustTest/images/*.txt',      # 项目根目录运行
        ]
        
        for pattern in patterns:
            image_files.extend(glob.glob(pattern))
        
        # 如果没有找到，尝试默认文件
        if not image_files:
            default_files = [
                'test_image_base64.txt',           # 当前目录
                'locustTest/test_image_base64.txt' # 项目根目录
            ]
            for default_file in default_files:
                if os.path.exists(default_file):
                    image_files = [default_file]
                    break
        
        # 加载所有图片
        for file_path in image_files:
            try:
                with open(file_path, 'r') as f:
                    image_data = f.read().strip()
                    if image_data:
                        cls.test_images.append(image_data)
                        print(f"✓ 加载图片: {os.path.basename(file_path)}")
            except Exception as e:
                print(f"✗ 加载失败 {file_path}: {e}")
        
        if cls.test_images:
            print(f"✓ 共加载 {len(cls.test_images)} 张测试图片")
        else:
            print(f"✗ 未找到测试图片")
    
    @classmethod
    def get_random_image(cls):
        """随机获取一张图片"""
        if not cls.test_images:
            return None
        return random.choice(cls.test_images)


# 用户行为
class UserFlow(SequentialTaskSet):
    """用户完整流程: 分析 → 生成回答"""
    
    def __init__(self, parent):
        super().__init__(parent)
        self.session_id = None
        self.start_time = None
    
    @task
    def step1_analyze(self):
        """步骤1: 分析图片（不需要问题）"""
        image = TestData.get_random_image()
        if not image:
            self.interrupt()
            return
        
        self.start_time = time.time()
        
        with self.client.post(
            "/api/analyze-image",
            json={
                "query": "",  # 空问题，只上传图片
                "image_base64": image
            },
            catch_response=True,
            name="分析图片",
            timeout=180
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "success":
                    self.session_id = data.get("session_id")
                    response.success()
                else:
                    response.failure("分析失败")
                    self.interrupt()
            else:
                response.failure(f"HTTP {response.status_code}")
                self.interrupt()
    
    @task
    def step2_complete(self):
        """步骤2: 生成回答"""
        if not self.session_id:
            self.interrupt()
            return
        
        with self.client.post(
            "/api/complete-answer",
            json={"session_id": self.session_id},
            catch_response=True,
            name="生成回答",
            timeout=180
        ) as response:
            total_time = time.time() - self.start_time
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "success":
                    response.success()
                    print(f"✓ 完成 | 总耗时: {total_time:.1f}秒")
                else:
                    response.failure("生成失败")
            else:
                response.failure(f"HTTP {response.status_code}")


# 用户类
class SimpleUser(HttpUser):
    tasks = [UserFlow]
    wait_time = between(1, 3)  # 用户间隔1-3秒


# 统计
@events.test_start.add_listener
def on_start(environment, **kwargs):
    print("\n" + "="*60)
    print("🚀 并发测试开始")
    print("="*60)
    TestData.load_images()
    print("="*60 + "\n")


@events.test_stop.add_listener
def on_stop(environment, **kwargs):
    print("\n" + "="*60)
    print("📊 测试结果")
    print("="*60)
    
    stats = environment.stats
    
    # 总体统计
    print(f"\n总请求数: {stats.total.num_requests}")
    print(f"成功数: {stats.total.num_requests - stats.total.num_failures}")
    print(f"失败数: {stats.total.num_failures}")
    print(f"失败率: {stats.total.fail_ratio * 100:.1f}%")
    
    # 分阶段统计
    analyze = stats.entries.get("分析图片")
    complete = stats.entries.get("生成回答")
    
    if analyze:
        print(f"\n📸 分析图片:")
        print(f"  平均: {analyze.avg_response_time/1000:.1f}秒")
        print(f"  P95: {analyze.get_response_time_percentile(0.95)/1000:.1f}秒")
    
    if complete:
        print(f"\n📝 生成回答:")
        print(f"  平均: {complete.avg_response_time/1000:.1f}秒")
        print(f"  P95: {complete.get_response_time_percentile(0.95)/1000:.1f}秒")
    
    if analyze and complete:
        total_avg = (analyze.avg_response_time + complete.avg_response_time) / 1000
        print(f"\n🎯 完整流程:")
        print(f"  平均总耗时: {total_avg:.1f}秒")
    
    print(f"\n平均RPS: {stats.total.total_rps:.2f}")
    print("\n" + "="*60 + "\n")
