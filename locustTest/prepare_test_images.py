#!/usr/bin/env python3
"""
准备多张测试图片
将图片转换为base64格式，用于并发测试
"""
import os
import base64
import sys


def image_to_base64(image_path):
    """将图片转换为base64"""
    try:
        with open(image_path, 'rb') as f:
            image_data = f.read()
            base64_data = base64.b64encode(image_data).decode('utf-8')
            
            # 判断图片格式
            ext = os.path.splitext(image_path)[1].lower()
            if ext in ['.jpg', '.jpeg']:
                mime_type = 'image/jpeg'
            elif ext == '.png':
                mime_type = 'image/png'
            elif ext == '.gif':
                mime_type = 'image/gif'
            else:
                mime_type = 'image/jpeg'
            
            return f"data:{mime_type};base64,{base64_data}"
    except Exception as e:
        print(f"✗ 转换失败 {image_path}: {e}")
        return None


def main():
    """主函数"""
    print("="*60)
    print("准备测试图片")
    print("="*60)
    
    # 创建images目录
    images_dir = 'locustTest/images'
    os.makedirs(images_dir, exist_ok=True)
    
    # 查找图片文件
    image_extensions = ['.jpg', '.jpeg', '.png', '.gif']
    image_files = []
    
    # 在当前目录和uploads目录查找
    search_dirs = ['.', 'uploads', 'locustTest']
    
    for search_dir in search_dirs:
        if os.path.exists(search_dir):
            for file in os.listdir(search_dir):
                if any(file.lower().endswith(ext) for ext in image_extensions):
                    image_files.append(os.path.join(search_dir, file))
    
    if not image_files:
        print("\n✗ 未找到图片文件")
        print("\n使用方法:")
        print("1. 将图片文件放在以下目录:")
        print("   - 当前目录")
        print("   - uploads/")
        print("   - locustTest/")
        print("\n2. 支持格式: .jpg, .jpeg, .png, .gif")
        print("\n3. 重新运行此脚本")
        return
    
    print(f"\n找到 {len(image_files)} 个图片文件:")
    for img in image_files:
        print(f"  - {img}")
    
    # 转换图片
    print(f"\n开始转换...")
    converted = 0
    
    for i, image_path in enumerate(image_files, 1):
        print(f"\n[{i}/{len(image_files)}] 转换: {os.path.basename(image_path)}")
        
        base64_data = image_to_base64(image_path)
        if base64_data:
            # 保存为txt文件
            output_file = os.path.join(
                images_dir, 
                f"test_image{i}_base64.txt"
            )
            
            with open(output_file, 'w') as f:
                f.write(base64_data)
            
            file_size = len(base64_data) / 1024
            print(f"  ✓ 保存到: {output_file}")
            print(f"  大小: {file_size:.1f} KB")
            converted += 1
    
    print("\n" + "="*60)
    print(f"✓ 转换完成: {converted}/{len(image_files)} 张图片")
    print(f"✓ 保存位置: {images_dir}/")
    print("="*60)
    
    # 显示使用说明
    print("\n使用说明:")
    print("1. 测试时会自动加载所有图片")
    print("2. 每个用户随机选择一张图片")
    print("3. 运行测试: ./locustTest/test_simple.sh")


if __name__ == '__main__':
    main()
