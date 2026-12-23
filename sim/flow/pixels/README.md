# 從 RV32 機器碼到 LCD 像素

在專案根目錄執行 `python3 sim/flow/pixels/pack.py`，用支援 DecompressionStream 的瀏覽器開啟 `build/soc/pixels/rv32-pixels.html`。離線頁面重播 [S2 計數器](../../../software/soc/s2/counter.c) 的第一張畫面。資料來自啟用 I／D Cache 的 [RTL SoC](../../../rtl/soc/rv32_s1_soc.sv)，不接受任意程式輸入。

- 選擇太陽、電池或數字，逐步查看 S 型指令欄位、運算元、位址、寫入、提交、DMA 和 RGB565 輸出。對照 `sw` 寫入兩個像素與 `sh` 只更新高半字或低半字。
- 「只看這條指令寫出的像素」以所選繪圖指令的 PC 篩選。點選任一像素後可用方向鍵微調。每次選取都會找到最後一次更新此像素的動態指令實例，並顯示這個位置總共被寫過幾次。
- 「重播整幀繪圖與掃描」先依寫入順序顯示影格記憶體的變化，接著顯示 LCD 掃描順序。兩段獨立加速。實際操作時間請看各事件的週期。

## 太陽中央的一次寫入

座標從左上角 (0, 0) 開始。選 (162, 210)，像素位址為 `0x80100000 + (210 × 240 + 162) × 2 = 0x80118B04`。以下週期從 ROM 預載完畢、解除重置後的第一拍起算。每拍 10 ns。

| 週期 | RTL 事件 |
| ---: | --- |
| 849,279 | 派發 PC `0x80000090`，機器碼 `0x010EA023`，ROB 標籤 `0xF8A1` |
| 849,280 | `sw x16, 0(x29)` 發射，x29 為 `0x80118B04`，x16 為 `0xFC8AFC8A` |
| 849,281 | AGU 計算有效位址，位移為 0 |
| 849,302 | LSU 送出請求。影格區繞過 D-Cache |
| 849,305 到 849,309 | AXI4 在 849,305 和 849,306依序接受位址和資料。849,308 寫入記憶體模型，下一拍指令退休 |
| 1,640,651 | PC `0x800007A8` 的另一條指令 `0x5137A223`，即 `sw x19, 1284(x15)`，經 AXI4-Lite 將 0 寫入 DISPLAY.SUBMIT |
| 3,825,376 | 顯示 DMA 的讀取位址獲 AXI4 接受 |
| 3,825,379 | 第 2 拍回傳含兩個像素的資料，寫入顯示 FIFO |
| 3,835,226 | pixel_valid 有效，輸出低半字 `0xFC8A`，RGB565 通道值為 (31, 36, 10) |

同一 PC 在迴圈中多次執行。首幀共 76,701 次影格寫入，按最後一次寫入各像素的 PC 統計如下。

| PC | 機器碼 | 指令 | 寫入次數 | 最終像素數 |
| --- | --- | --- | ---: | ---: |
| 0x80000090 | 0x010EA023 | sw x16, 0(x29) | 72,209 | 74,036 |
| 0x8000004C | 0x00F51023 | sh x15, 0(x10) | 2,381 | 1,521 |
| 0x8000007C | 0x00F61023 | sh x15, 0(x12) | 2,111 | 1,243 |

## 驗證與重建

沿用 [S2 工具鏈](../../../verification/soc/s2/README.md)。本次從 `8b6102b` 的設計出發，加入僅在定義 `RV32_PIXEL_TRACE` 時啟用的[被動觀測點](pixel_trace.svh)。使用 Verilator 4.038、xPack RISC-V GCC 15.2.0 和 Python 3.10 以上。建置會重建 S2 韌體，原始事件留在 build 目錄。以下依序擷取、比對解壓後的內容、注入錯誤並測試瀏覽器。最後一項需要 Playwright Python 和 Chromium。

```bash
sim/flow/pixels/run.sh
cmp <(gzip -dc build/soc/pixels/frame.json.gz) <(gzip -dc sim/flow/pixels/frame.json.gz)
python3 sim/flow/pixels/test_extract.py
python3 sim/flow/pixels/pack.py
python3 sim/flow/pixels/check.py
```

[抽取器](extract.py)核對 S2 映像、派發與退休機器碼、ROB 標籤生命週期、發射運算元、AGU 和 LSU。對每筆交易獨立比對 AXI4 位址、資料、WSTRB 和回應，再重建記憶體。顯示端逐一核對 4,800 個突發讀取、38,400 拍資料、FIFO 讀寫槽位和 76,800 個像素。FIFO 計數取時脈邊緣前的值。重播資料按欄位做相鄰差分，再用 gzip 壓縮。

兩次原始事件逐 byte 一致。首幀 CRC32 `7E619AB1` 與[封存結果](../../../verification/soc/s2/results.json)相同。另測試錯誤基底、WSTRB、DMA 資料、同拍入列計數和最後輸出。此例未注入按鍵，未追蹤取指到派發前的每一步，也未串接 S4 中文收件或 OS。
