#!/bin/bash

# =========================================================
# HTM/HM 单视频 ROI 联合编码测试脚本
# =========================================================

# 【1】编码器执行文件与全局配置
# 注意: 请根据你实际编译出来的执行文件名称修改（可能带后缀比如 d，或者在 bin 目录下）
ENCODER_BIN="./bin/TAppEncoderStatic" 
# 这里默认使用随机访问配置，适合通用测试，你也可以换成 lowdelay_P
# CFG_FILE="./cfg/HM/encoder_randomaccess_main.cfg" 
CFG_FILE="./cfg/HM/encoder_randomaccess_main.cfg"

# 【2】输入/输出路径配置 (后续换视频只需改这里)
# 刚才生成了对应 txt 矩阵的那个原始 YUV 视频
INPUT_YUV="/home/nex/Autonomous_Driving_Video_Coding/yuv_multiview_outputs/scene-0061_CAM_FRONT_12fps.yuv"

# 【4】宏观编码参数
# 基础 QP。C++ 代码会以 32 为基准：背景被强行拉升到 47，ROI 被强行压低到 22
BASE_QP=22
# 最终生成的 H.265 压缩码流文件
OUTPUT_BIN="./8x8_different_qp/QP=${BASE_QP}/scene-0061_CAM_FRONT_ROI_juxing_QP${BASE_QP}_8x8.bin"

# 编码器内部重建的 YUV 视频（强烈建议保留，之后可用它和原视频计算 PSNR/SSIM 画质损失）
RECON_YUV="./8x8_different_qp/QP=${BASE_QP}/scene-0061_CAM_FRONT_ROI_juxing_QP${BASE_QP}_8x8.yuv"

# 【3】视频源规格参数
WIDTH=1600
HEIGHT=900
FPS=12

# 👇👇👇 新增自动计算 YUV 总帧数的逻辑 👇👇👇
# 1. 获取 YUV 文件总大小 (字节)
FILE_SIZE=$(stat -c%s "$INPUT_YUV")

# 2. 计算单帧 YUV 4:2:0 的字节大小 (宽 * 高 * 1.5)
FRAME_SIZE=$((WIDTH * HEIGHT * 3 / 2))

# 3. 相除得到绝对准确的总帧数
FRAMES=$((FILE_SIZE / FRAME_SIZE))
FRAMES=5
# 👆👆👆 自动计算结束 👆👆👆

# =========================================================
# 执行编码命令
# =========================================================
echo "========================================================"
echo "🚀 开始基于 ROI 矩阵的 HTM 视频底层编码测试..."
echo "▶ 输入视频: $INPUT_YUV"
echo "▶ 画面规格: ${WIDTH}x${HEIGHT} @ ${FPS}fps"
echo "▶ 基础 QP:  $BASE_QP | 编码帧数: $FRAMES 帧"
echo "========================================================"

# 开始调用 C++ 核心编码器
$ENCODER_BIN \
    -c $CFG_FILE \
    -i $INPUT_YUV \
    -wdt $WIDTH \
    -hgt $HEIGHT \
    --InputChromaFormat=420 \
    --ChromaFormatIDC=420 \
    --MaxChromaFormatConstraint=420 \
    --ConformanceWindowMode=1 \
    -fr $FPS \
    -f $FRAMES \
    --MaxCuDQPDepth=3 \
    -q $BASE_QP \
    -b $OUTPUT_BIN \
    -o $RECON_YUV

echo ""
echo "✅ 编码全链路执行完毕！"
echo "📦 压缩码流已保存至: $OUTPUT_BIN"
echo "🎞️ 重建视频已保存至: $RECON_YUV"