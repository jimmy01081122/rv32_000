# 單機 SoC 裸機整合與重播

2026-12-14 UTC · [位址表與暫存器契約](../../../docs/S1_INTERFACES.md) · [RTL 頂層](../../../rtl/soc/rv32_s1_soc.sv) · [韌體](../../../software/soc/s1)

## 重播

在專案根目錄依序執行。量測使用 Verilator 4.038、G++ 11.4、xPack RISC-V GCC 15.2.0、Python 3.10、GNU Make。交叉編譯器可用 `RISCV_CC` 指定，預設為 `riscv-none-elf-gcc`。兩個腳本都從 [JSON](../../../rtl/soc/s1_map.json) 產生 `build/soc/s1/s1.svh` 與 `s1.h`。Verilator 啟用斷言，使用單時脈同步重置。

```sh
bash verification/soc/s1/run.sh
bash verification/soc/s1/system.sh
sha256sum -c verification/soc/s1/SHA256SUMS
```

[本輪輸出](results.txt)保留各案例的觀察值。第一個腳本檢查靜態模型並建置五個獨立 RTL 測試。第二個腳本建置 ELF、裸機段、開機映像與兩個 Verilator 模型。系統測試使用固定的背壓及按鍵時間，無需顯示器。SHA256SUMS 適用於這次工具鏈產生的韌體。重跑單一案例可在 `build/soc/s1` 下執行 `direct/run direct`、`rom/run normal` 或 `rom/run keys`。

## 已覆蓋的行為

| 層級 | 驗收內容 |
| --- | --- |
| 解碼與 TEST | 只接 TEST 時，掃過整頁 4,096 個讀取位址及 65,536 組位址與寫入遮罩。核對 DECERR、SLVERR、重置五個階段、讀寫同拍、AW／W 三種次序、R／B 背壓 |
| UART、INPUT | 各 16 筆，空讀、重讀、ACK、滿載、指標回繞、同拍事件及溢位清除競爭。UART TX 使用 ready/valid，RX 與按鍵由主機單拍注入 |
| AXI4 | 三個主動請求來源持續競爭，72 次授權，檢查輪流服務、地址與資料保持、錯誤回傳至正確來源 |
| 顯示 | 以 100 MHz 模擬時脈每 3,125 拍累加 72 像素，平均 30 Hz。獨立跑四張影格，刻意讓第一筆讀取跨過第一張結尾，檢查欠載、延後釋放前景頁、讀錯、旗標清除與恢復 |
| 直接啟動 | `hello.S` 經 TEST、SRAM 與三次例外返回，UART 在主機暫停接收後送出完整的 `RV32 mobile SoC ready` 與換行。第 5,316 拍觀察到成功 B 握手 |
| ROM 啟動 | 同一份 316-byte 應用程式，含載入 ROM 的重置週期，在第 46,500 拍觀察到成功。核對 ROM 與應用入口各自設定 sp 為 `0x20020000` |
| 非法啟動 | 錯誤 magic、截短、區域越界、入口未對齊、入口超界、payload 單位元翻轉、ROM 首條非法指令共七例。只允許一次 TEST.RESULT 寫入，禁止進入應用及輸出字元 |
| 按鍵與畫面 | 韌體畫出 0，讀取按下與放開後畫出 1。兩張 240 × 320 影格共 153,600 個像素逐一比對，檢查 9,600 筆 DMA burst 和 30 筆 CPU 半字寫入 |

系統案例使用 [C++ 主機模型](system.cpp)。8 MiB 外部 RAM 起始為零，CPU 只繪製左上角 3 × 5 字格。掃描資料經過 RTL 讀取，不從主機 RAM 直接取圖作為結果。按鍵碼 42 在已輸出 100 與 103 個像素時送入。暫停案例在 50 至第 2,000 個像素前停止接受新的取指，保留先前交易的排空時間。從第 100 個像素開始檢查暫停期間零退休、零 MMIO 請求，且記憶體寫入數維持 15。DMA 與按鍵輸入持續運作。這個控制只停止取指，時脈與週期計數器繼續運作。

## 啟動與例外

`ROM_BOOT=0` 的整合測試從 APP 直接執行同一個裸機段，使用 SoC 的 SRAM 堆疊。原本 CPU 回歸仍用獨立模擬器、直接 ELF 與 1 MiB 記憶體設定。`ROM_BOOT=1` 的重置入口及例外入口分別為 0 和 0x100。主機只在重置期間寫入 8 KiB ROM，預載外部 RAM 後才解除重置。

[封裝工具](../../../software/soc/s1/image.py)限定單一已初始化的 ELF32 可執行段。原型映像的前 20 bytes 依序是五個小端序整字，分別為 magic `0x314D5652`、載入基址、payload 長度、入口及 CRC-32/ISO-HDLC。CRC 範圍為緊接的 payload，初值與最後 XOR 均為全 1，反射多項式 `0xEDB88320`。測試將 payload 預載於 `0x80000000`，將標頭與主機實際提供的 byte 數放入 ROM 最後 24 bytes。[ROM 程式](../../../software/soc/s1/boot.S)檢查範圍、入口與 CRC 後才跳轉。失敗寫回 `0x80000101` 至 `0x80000106`。此格式依賴可信的主機預載器，沒有驗證來源、保護標頭或實作快閃記憶體。

應用程式刻意讀取未對應的區塊、寫入唯讀 ID 及從 UART 取指。韌體逐次核對 mcause 5、7、1 與 mepc、mtval，經 MRET 恢復。主機另檢查禁止取指沒有造成 UART AR。

## ROM 與 APP 的分支預測衝突

首次 ROM 測試以 10-bit BTB tag 執行時，CRC 已通過，第二次 MRET 後卻從 `0x800000A0` 的 AUIPC 走到 `0x000000A4`。預測器比對 PC[17:8]，沿用了 ROM 迴圈在 `0x000000A0` 訓練的分支目標。普通算術指令無分支恢復，錯誤路徑因此退休。直接啟動並未訓練該 ROM 分支。

`f6d4628` 改為 PC[31:8]，64 筆共增加 896 個標籤位元。系統測試持續檢查移交後的退休 PC。這次未重測 27 項效能、面積與時序。原始 CPU 的數字保留其原有版本範圍。

## 範圍

外部 AXI4 採單一 ID、同時一筆，I／D 單拍，DMA 八拍。從端須遵守 RLAST 並與 CPU 共用重置，沒有永久停滯的逾時恢復。顯示有 480-byte FIFO，欠載或讀錯後剩餘像素輸出黑色，等待舊讀取結束及影格邊界再恢復。顯示暫存器位於原型區塊 `0x40000500`。S1 只驗證固定兩張圖樣和一次按下／放開，無持續互動、3D 視窗、Cache、中斷或 RTOS。[S2](../s2/README.md)另外驗證持續輸入、3D 與可選的 Cache。雙機通訊仍為獨立測試。

## 既有 CPU 的受影響路徑

本次另外重新建置預設重置向量的 CPU，使用斷言版模擬器。取指接腳 100,000 拍、延遲取指等 48 例、原生裝置順序 8 例、例外 40 例、混合流量及 FIFO 10 例皆通過。雙機文字測試仍為一般 632 ticks、背壓 915 ticks，斷線及破壞內容均無回覆。舊版測試另須安裝 GNU objcopy 與 RISC-V nm。

```sh
set -e
o=build/soc/s1
SIM_BUILD_DIR="$o/legacy" SIM_ASSERTIONS=1 bash scripts/build_sim.sh 2
sim="$o/legacy/rv32_ooo_sim"
bash verification/soc/cache_preflight/run_fetch.sh
python3 verification/soc/cache_preflight/check.py --extended --sim "$sim" --out "$o/fetch"
python3 verification/soc/check_mmio_order.py --sim "$sim" --out "$o/native"
python3 verification/soc/device_order/check_faults.py --sim "$sim" --out "$o/faults"
python3 verification/soc/device_order/check_mixed.py --sim "$sim" --out "$o/mixed"
bash verification/soc/mmio_fifo/build.sh
python3 verification/soc/mmio_fifo/check.py
cmp build/soc/mmio-study/safety.json verification/soc/mmio_fifo/safety.json
bash verification/soc/text_pair/run.sh
```
