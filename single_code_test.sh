#!/bin/bash

# ==========================================
# 1. 定义基础路径与变量
# ==========================================
INPUT_DIR="../../yuv_multiview_outputs"
OUTPUT_DIR="./coding_results"
QP_LIST=(22)

# 定义 nuScenes 的 6 个摄像头视角
VIEWS=("FRONT" "FRONT_LEFT" "FRONT_RIGHT" "BACK" "BACK_LEFT" "BACK_RIGHT")
SCENE_ID="scene-0061"

# 确保输出目录存在
mkdir -p "$OUTPUT_DIR"

# ==========================================
# 2. 预扫描：计算 6 个视角的最大公共帧数
# ==========================================
echo "================================================================="
echo " 🔍 正在扫描视角文件，计算最大公共对齐帧数..."
echo "================================================================="

# YUV 4:2:0 8-bit 每帧大小 (1600 * 900 * 1.5)
FRAME_SIZE_BYTES=$((1600 * 900 * 3 / 2))
MAX_COMMON_FRAMES=9999999
VALID_VIEWS_COUNT=0

for VIEW in "${VIEWS[@]}"
do
    FILE_BASE_NAME="${SCENE_ID}_CAM_${VIEW}_12fps"
    INPUT_YUV="${INPUT_DIR}/${FILE_BASE_NAME}.yuv"
    
    if [ -f "$INPUT_YUV" ]; then
        # 获取文件大小 (兼容 Linux stat 命令)
        FILE_SIZE=$(stat -c %s "$INPUT_YUV")
        # 计算当前文件的实际帧数
        CURRENT_FRAMES=$((FILE_SIZE / FRAME_SIZE_BYTES))
        
        echo "[i] $VIEW 视角文件大小: $FILE_SIZE 字节 -> 包含 $CURRENT_FRAMES 帧"
        
        # 寻找最小值作为最大公共帧数
        if [ "$CURRENT_FRAMES" -lt "$MAX_COMMON_FRAMES" ]; then
            MAX_COMMON_FRAMES=$CURRENT_FRAMES
        fi
        ((VALID_VIEWS_COUNT++))
    else
        echo "[!] 警告: 未找到文件 $INPUT_YUV"
    fi
done

if [ "$VALID_VIEWS_COUNT" -eq 0 ]; then
    echo "❌ 错误: 未找到任何有效的 YUV 文件，请检查路径！"
    exit 1
fi

echo "✅ 扫描完毕。为保持序列严格同步，设定统一编码帧数为: $MAX_COMMON_FRAMES 帧"
FRAMES_TO_ENCODE=$MAX_COMMON_FRAMES

# ==========================================
# 3. 循环遍历 QP 列表并执行编码
# ==========================================
for QP in "${QP_LIST[@]}"
do
    echo "================================================================="
    echo " 🚀 正在执行多视角批量编码测试 | 当前 QP = $QP "
    echo "================================================================="
    
    for VIEW in "${VIEWS[@]}"
    do
        FILE_BASE_NAME="${SCENE_ID}_CAM_${VIEW}_12fps"
        INPUT_YUV="${INPUT_DIR}/${FILE_BASE_NAME}.yuv"
        LOG_FILE="${OUTPUT_DIR}/${FILE_BASE_NAME}_QP${QP}.txt"
        OUTPUT_BIN="${OUTPUT_DIR}/${FILE_BASE_NAME}_QP${QP}.bin"
        OUTPUT_YUV="${OUTPUT_DIR}/${FILE_BASE_NAME}_QP${QP}_rec.yuv"
        
        if [ ! -f "$INPUT_YUV" ]; then
            continue
        fi

        echo -e "\n[>] 当前处理: $VIEW 视角"
        
        # ⚠️ 注意: Bash 多行命令中不能出现带 # 的注释行，已修正参数排列
        ./bin/TAppEncoderStatic \
          -c cfg/HM/encoder_randomaccess_main.cfg \
          -i "$INPUT_YUV" \
          --SourceWidth=1600 \
          --SourceHeight=900 \
          --InputChromaFormat=420 \
          --ChromaFormatIDC=420 \
          --MaxChromaFormatConstraint=420 \
          --MaxBitDepthConstraint=8 \
          --FrameRate=12 \
          --InputBitDepth=8 \
          --ConformanceWindowMode=1 \
          --FramesToBeEncoded=$FRAMES_TO_ENCODE \
          --QP=$QP \
          -b "$OUTPUT_BIN" \
          -o "$OUTPUT_YUV" \
          2>&1 | tee "$LOG_FILE" | awk -v total="$FRAMES_TO_ENCODE" '
          /POC / {
              count++;
              # 防止因特殊情况导致 count 超过 total 时除法报错
              if (count > total) count = total; 
              percent = int((count / total) * 100);
              
              # 绘制进度条
              printf "\r[\033[32m"; 
              for(i=0; i<50; i++) {
                  if (i < percent/2) printf "=";
                  else if (i == int(percent/2)) printf ">";
                  else printf " ";
              }
              printf "\033[0m] %d%% (%d/%d 帧)", percent, count, total;
              fflush();
          }'
          
        echo "" 
    done
done

echo "================================================================="
echo "✅ 所有视角测试完成！bin、重建 yuv 和 txt 日志文件已存入 $OUTPUT_DIR。"
echo "================================================================="