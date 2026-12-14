# RV32 Handset Lab

這台可旋轉的模擬裝置執行[裸機計數器](../../software/soc/s2/counter.c)。按鍵送入 INPUT FIFO，韌體讀取事件並寫入 ACK，只計算按下的動作。CPU 以軟體繪製字型、圖示與山景，填好兩張背景頁後只重畫數字區。Three.js 把 240 × 320 的 RGB565 像素貼到 3D 機身。主機不自行繪製數字。

## 操作

打開 `rv32-handset.html`，按左右方向鍵或機身的減號與加號來調整數值，按 C 歸零。範圍 000 到 999，兩端循環。拖曳旋轉機身，取景框按鈕可回到正面。切換至 LCD 就能單獨看螢幕。下載鍵輸出小端序原始影格，每檔 153,600 bytes。CRC32 以這些 bytes 計算。

| 模式 | 畫面來源 | 暫停與時間 |
| --- | --- | --- |
| 即時操作 | [指令級功能模型](machine.js)從 APP 起點執行 counter.bin，按 DISPLAY.SUBMIT 取出前景頁 | 每秒最多處理 30 次提交。暫停時仍能排隊，繼續後才執行韌體 |
| RTL 重播 | 實際 Verilator 像素輸出的五張固定影格，順序為 000、001、002、001、000 | 每 1.5 秒播放一張，可暫停。禁止輸入。僅在建置時具備完整且吻合的擷取檔時提供 |
| RTL 連線 | [Verilator 程序](scan.cpp)從 Boot ROM 啟動，逐拍執行 CPU、周邊及 DMA。主機只輸出 pixel_valid 指示的完整掃描影格 | 使用下方本機服務才有此模式。暫停阻止新取指，已接受的交易與 DMA 繼續。主機每張畫面需數十秒，首次開機還需繪製背景 |

所有模式共用同一個像素轉換器，沒有 WebGL 2 時會退回平面 LCD。第一版按鍵以按下與放開一對事件送入。功能模型的 16 筆佇列可保留八次操作，容量不足時會拒絕整對。RTL 依照硬體逐筆判定溢位。功能模型僅實作程式所需的 RV32IM 子集與周邊行為，不涵蓋 ROM、硬體時序、快取、例外或錯誤路徑。五幀比較的適用範圍為指定的操作序列。

## 建置與重播

在專案根目錄執行。沿用 [S1 工具鏈](../../verification/soc/s1/README.md)。前端使用 Node.js 24、npm、Three.js 與 esbuild。建置完畢的單一 HTML 可離線使用，無需 CDN 或外部服務。只需功能模型時可將第一個指令換成 `sim/handset/firmware.sh`，略過擷取和 `npm test`。

```sh
sim/handset/rtl.sh
(cd build/soc/s2 && ./scan --capture >frames.rgb565 2>scan.log)
(cd sim/handset && npm ci && npm test && npm run build)
python3 sim/handset/serve.py
```

用本機瀏覽器開啟 `http://127.0.0.1:3185/`，或單獨取走 `build/soc/s2/rv32-handset.html`。主機服務限本機、單一操作分頁。新連線會取代舊模擬，超過 20 秒未輪詢會結束程序。可用 `--port` 改變連接埠。重置或切換模式會清除目前狀態。啟用 RTL 連線需要本機能執行剛建置的 Linux 二進位檔。主機服務使用預設的旁路版，快取版透過以下比較流程執行。

[重現測試與效能範圍](../../verification/soc/s2/README.md)
