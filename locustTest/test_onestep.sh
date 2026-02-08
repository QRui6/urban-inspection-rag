#!/bin/bash
# 一次性接口测试 - 测试 /api/analyze-and-answer

HOST="http://localhost:5000"

echo "======================================"
echo "一次性接口并发测试"
echo "/api/analyze-and-answer"
echo "======================================"

# 检查环境
if ! curl -s -f "$HOST/api/health" > /dev/null; then
    echo "✗ API服务未运行"
    echo "请先启动: python api_async.py"
    exit 1
fi

# 检查测试图片（支持多个位置）
if [ -f "test_image_base64.txt" ]; then
    echo "✓ 找到测试图片: test_image_base64.txt"
elif [ -f "locustTest/test_image_base64.txt" ]; then
    echo "✓ 找到测试图片: locustTest/test_image_base64.txt"
elif [ -f "images/test_image1_base64.txt" ]; then
    echo "✓ 找到测试图片: images/test_image*.txt"
else
    echo "✗ 测试图片不存在"
    echo "请确保以下位置之一有测试图片:"
    echo "  - locustTest/test_image_base64.txt"
    echo "  - locustTest/images/test_image*.txt"
    exit 1
fi

echo "✓ 环境检查通过"
echo ""

# 创建报告目录（根据当前位置）
if [ -f "locustfile_onestep.py" ]; then
    mkdir -p reports
else
    mkdir -p locustTest/reports
fi

# 选择测试
echo "选择测试场景:"
echo "1. 10用户并发测试 (5分钟)"
echo "2. 30用户并发测试 (5分钟)"
echo "3. 50用户并发测试 (5分钟)"
echo "4. 全部测试 (依次执行，每个5分钟，间隔2分钟)"
read -p "输入选项 (1-4): " choice

run_test() {
    users=$1
    timestamp=$(date +%Y%m%d_%H%M%S)
    echo ""
    echo "======================================"
    echo "测试 ${users} 用户并发 (5分钟)"
    echo "接口: /api/analyze-and-answer"
    echo "======================================"
    
    # 检测当前目录，自动调整路径
    if [ -f "locustfile_onestep.py" ]; then
        # 在locustTest目录下运行
        LOCUSTFILE="locustfile_onestep.py"
        REPORT_DIR="reports"
    else
        # 在项目根目录运行
        LOCUSTFILE="locustTest/locustfile_onestep.py"
        REPORT_DIR="locustTest/reports"
    fi
    
    mkdir -p "$REPORT_DIR"
    
    uv run locust -f "$LOCUSTFILE" \
        --host=$HOST \
        --users=$users \
        --spawn-rate=5 \
        --run-time=5m \
        --headless \
        --html="${REPORT_DIR}/onestep_${users}users_${timestamp}.html" \
        --csv="${REPORT_DIR}/onestep_${users}users_${timestamp}"
    
    echo ""
    echo "✓ ${users}用户测试完成"
    echo "📊 报告: ${REPORT_DIR}/onestep_${users}users_${timestamp}.html"
    echo ""
}

case $choice in
    1)
        run_test 10
        ;;
    2)
        run_test 30
        ;;
    3)
        run_test 50
        ;;
    4)
        echo ""
        echo "将依次执行 10/30/50 用户测试 (每个5分钟)"
        read -p "确认继续? (y/n): " confirm
        if [ "$confirm" = "y" ]; then
            run_test 10
            echo "等待队列清空 (2分钟)..."
            sleep 120
            
            run_test 30
            echo "等待队列清空 (2分钟)..."
            sleep 120
            
            run_test 50
        fi
        ;;
    *)
        echo "无效选项"
        exit 1
        ;;
esac

echo "======================================"
echo "测试完成！"
echo "======================================"

# 根据当前位置显示报告
if [ -f "locustfile_onestep.py" ]; then
    echo "报告位置: reports/"
    ls -lht reports/onestep_*.html 2>/dev/null | head -3 || echo "未找到报告文件"
else
    echo "报告位置: locustTest/reports/"
    ls -lht locustTest/reports/onestep_*.html 2>/dev/null | head -3 || echo "未找到报告文件"
fi

echo ""
echo "提示: 一次性接口的优势"
echo "  ✓ 只需一次API调用"
echo "  ✓ 避免两次排队等待"
echo "  ✓ 在同一Worker中连续处理"
echo "  ✓ 响应时间更快"
