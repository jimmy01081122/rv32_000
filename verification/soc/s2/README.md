# S2 互動測試與 Cache 對照

2026-12-14 UTC · [介面與操作](../../../sim/handset/README.md) · [測量結果](results.json) · [S1 回歸](../s1/README.md)

## 驗收方法

同一份 RV32IM 映像在指令級功能模型、Cache 旁路與啟用兩種 RTL 設定下執行。Verilator 的擷取模式在每張的第 100 個像素之後依序送入加一、加一、減一及歸零，各自伴隨放開事件。輸入使用硬體接腳，240 × 320 × 2 bytes 全由 DMA 掃描輸出。比較五張完整畫面，依序為 000、001、002、001、000。每張應有 4,800 次八拍讀取。主機端固定地址、資料、回應背壓規律。

- `npm test` 比較功能模型和 RTL 每個 byte，檢查 FIFO 容量、連續操作與雙向回繞。打包時再比對，避免在韌體變更後混入舊畫面。
- [browser.py](browser.py)以 Chromium 載入單檔，測試 WebGL 鍵帽命中、旋轉、鍵盤、暫停佇列、LCD、下載重讀、重播、重置及 320 至 1,280 px 版面。
- [live.py](live.py)從瀏覽器啟動實際模擬程序，暫停、送一次加一、繼續。核對前兩張影格的 CRC32。這裡的暫停在開機早期，另有 S1 測試在輸出像素期間確認停止退休與 MMIO。
- [cache.cpp](cache.cpp)覆蓋二路替換、八個字偏移、逐 byte 寫入、寫入未命中不配置、旁路、B 錯誤、各拍 R 錯誤、填入中失效與重置。
- [refetch.S](refetch.S)測試 CPU 在外部資料區的整字與半字寫穿透、影格單拍讀取、APP 自改指令。加入 FENCE 以免讀取只命中 LSU 轉送而未觸及 AXI。先呼叫含跳躍的函式，再將該跳躍改成 ADDI、執行 FENCE.I，呼叫同位址須得到 2。核對同一行讀取三次，涵蓋 ROM CRC、修改前與修改後取指。

## 重現

先按[建置步驟](../../../sim/handset/README.md)完成旁路擷取與單檔打包。以下命令從專案根目錄執行。Playwright 可透過 `CHROMIUM` 選定瀏覽器。最後一項需要另開終端執行 `python3 sim/handset/serve.py`。

```sh
(cd build/soc/s2 && ./scan --bench 2>baseline.log)
CACHE=1 sim/handset/rtl.sh
verification/soc/s2/cache.sh
verification/soc/s2/refetch.sh
(cd build/soc/s2 && ./scan-cache --capture >cached.rgb565 2>cached.log)
python3 verification/soc/s2/compare.py >build/soc/s2/results.json
cmp build/soc/s2/results.json verification/soc/s2/results.json
python3 verification/soc/s2/browser.py
python3 verification/soc/s2/live.py
```

## 測量界線

以 100 MHz 模擬時脈、相同主機 AXI4 模型，計至第一筆合法 DISPLAY.SUBMIT 執行。包含重置載入、ROM CRC、啟動、首次背景與數字繪製。計數器取樣包含當拍已接受的交易。未完成的原生請求可能尚未送出 AXI 地址。命中率計入已接受的外部投機取指，以及 ROM 檢查 APP 的資料讀取。主機實際運行時間隨併行負載變化。

| 首次提交前 | 旁路 | 啟用 |
| --- | ---: | ---: |
| 模擬週期 | 3,339,730 | 1,642,699 |
| 模擬時間 | 33.39730 ms | 16.42699 ms |
| CPU 單拍 AXI 讀地址 | 575,394 | 0 |
| CPU 八拍填入讀地址 | 0 | 141 |
| 已要求讀取的資料量 | 2,301,576 B | 4,512 B |
| 已完成 AXI 寫入 | 76,701 | 76,701 |

**首次提交加速 2.033 倍**。I 命中 610,775／610,841，D 可快取讀取命中 2,658／2,733。這個程式的載入段只有 2,383 bytes，大量重複執行短迴圈，兩個 8 KiB Cache 都能容納。這些數字只適用於這個程式與測試模型。固定掃描為每秒 30 張模擬影格，掃完第一張還要再等約 33.33 ms 的模擬時間。旁路版五張擷取用了 20,006,397 拍，在本次主機上約 345 秒。沒有重新量測 27 項 CPU 工作負載、面積或實體時序。

## RTL 與限制

`rv32_s1_soc.CACHE` 預設為 0。設為 1 後啟用[兩個獨立實例](../../../rtl/soc/rv32_s2_cache.sv)，每側 128 組、二路、32 bytes 一行，未命中時每側阻塞至回應。外部 AXI4 仍為單筆，與顯示 DMA 輪流授權。D 採寫穿透，B 成功後更新命中行，寫入失敗使該行失效。ROM、SRAM、影格及 MMIO 旁路。FENCE.I 使 I-Cache 失效，舊填入的回應仍須消耗。這裡沒有通用的 DMA 快取一致性或多核心協定。

## 版本與已知邊界

- `e3f3798` 完成單機操作、功能模型與旁路擷取，`5825257` 接入快取並量測初次提交與五張快取版影格。執行環境為 Verilator 4.038、G++ 11.4、xPack RISC-V GCC 15.2、Node.js 24.22、Three.js 0.180.0。服務使用 Python 標準函式庫，瀏覽器測試另需 Playwright。
- 在 `5825257` 的快取版測試「將跳躍改成 ADDI」時，即使觀察到重新讀取該指令行，舊 BTB 目標仍讓新指令後的 PC 錯誤，TEST.RESULT 為 `0x80000001`。`d876fa3` 在 FENCE.I 退休時清除 BTB 有效位，同一測試得到 `0x80000000`。這次修正也適用於未開啟 Cache 的 CPU。
- 計數器韌體沒有 FENCE.I。完整五張對照在 BTB 修正前執行，修正後以快取版重跑至首次提交，結果與讀寫計數完全相同。此後的軟體更新若改變映像，須重新擷取後再打包。
- 功能模型及硬體啟動途徑不同。前者直接執行 APP，後者包含 ROM 驗證。RTL 即時控制是單一程序，主機送出命令後至輸入腳位的週期受模擬進度影響。精確重播使用固定像素位置的擷取腳本。

`d876fa3` 另通過取指接腳 100,000 拍及預設直接啟動的 48 項取指回歸。重現指令如下。

```sh
bash verification/soc/cache_preflight/run_fetch.sh
SIM_BUILD_DIR=build/soc/s2/legacy SIM_ASSERTIONS=1 bash scripts/build_sim.sh 1
python3 verification/soc/cache_preflight/check.py --extended \
    --sim build/soc/s2/legacy/rv32_ooo_sim --out build/soc/s2/fetch
```
