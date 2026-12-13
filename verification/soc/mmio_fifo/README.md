# S1 裝置順序實驗 · 讀取即出列

2026-12-13。以 `5d594dfb5ba3253f50e2d444bb8eb14bf487d827` 的 CPU、[AXI4-Lite 橋](../../../rtl/soc/rv32_axil_bridge.sv)及[原型頂層](../text_pair/text_node.sv)測試。頂層另引出退休和發射觀測訊號。[原生埠測試](../../../docs/evidence/soc-mmio-preflight/README.md)在當時的兩種建置各重現兩例違規。修正後的結果見[選擇性排序](#已實作的選擇性排序)。本實驗進一步讓交易產生可見副作用。

[模擬從端](fifo.cpp)將 `0x40000000` 當成測試專用 FIFO，初值依序為 17、34。AR 交握時取出隊首，AW 與 W 都交握後才附加新值。此位址只在本測試使用，雙端文字原型有自己的位址語意。CPU 將最後一筆結果寫往測試出口，檢查器另比對退休 PC 序列、指令字、退休 load 值與實際匯流排操作。所有外部讀寫均回覆成功。

## 實測

每個 [RV32IM 程式](probe.S)各跑兩組時序。`fast` 使用下一拍回應，`slow` 限制 AR 每四拍可接受一次，R 延遲五拍，寫入 W 先於 AW，B 延遲三拍。取指固定一拍。兩種時序的功能判定一致。

| 案例 | 預期效果 | 修正前 base | LSU 原地等待 hold | 發射前全部等待 head |
| --- | --- | --- | --- | --- |
| SQUASH 錯誤分支，FENCE 後再讀 | 只取 17 | 出列兩次，只退休 34 | 停滯 | 通過 |
| LIVE 有效分支，FENCE 後再讀 | 依序取 17、34 | 通過 | 停滯 | 通過 |
| FORWARD 同址寫 99 再讀 | 寫入後取 17 | 只寫未讀，轉送 99 | 通過 | 通過 |
| REORDER 第一筆讀位址依賴除法，第二筆已就緒 | 依序取 17、34 | 退休值為 34、17 | 停滯 | 通過 |
| RAM 除法期間獨立讀取 | 讀取首條指令字 | 通過 | 通過 | 通過，失去重疊 |
| 兩組時序的功能通過數 | 10 | 4 | 4 | 10 |

[逐例紀錄](study.json)中 R 表示 FIFO 讀、W 表示 FIFO 寫、M 表示 RAM 讀。測試出口不列入操作序列。`done` 表示已退休出口寫入，`passed` 表示符合該案例的功能條件。拍號從 0 起，前十拍為重置。這些程式只量測局部行為，不能推算 27 項工作負載的效能。

- **修正前核心**允許年輕 load 先發出，且同址 store 可直接轉送。橋接器一次只處理一筆交易，仍會忠實執行收到的錯誤請求。即使下一次正確讀取前有 FENCE，也無法取回已被移除的資料。
- **LSU 原地等待**停用該位址的轉送，僅當完整 ROB tag 匹配有效的隊首 load 才送出。在停滯案例中，DIVU 於第 52 拍退休。第 53 至 511 拍，年輕 load 持續占用 EX0，已就緒的隊首指令無法發射。此時沒有外部交易能解除等待。這是此對照設計引入的問題。
- **發射前全部等待**在整數發射佇列檢查隊首資格，此時尚無有效位址，因此涵蓋所有 load。RAM 案例首次 AR 交握由第 20 拍延至第 55 拍，慢速由 21 延至 57。出口退休由 58 延至 63，慢速由 61 延至 72。這可作功能參考，仍須評估實際工作負載成本。

## 已實作的選擇性排序

[目前版本](../../../experiments/soc-mmio-order-v1/README.md)採用 ROB 槽位暫存裝置讀取。[十項測試](safety.json)全數通過。除核對上表預期的值及交易次數，另要求各程式的首次 FIFO 讀取都晚於 DIVU 退休，普通 RAM 的首次讀取早於 DIVU 退休。RAM 快、慢兩組首次 AR 仍在第 20、21 拍，出口退休仍在第 58、61 拍。

## 重現

使用 Verilator 4.038、G++ 11.4.0、GNU Make、xPack RISC-V GCC 15.2.0、Python 3.10 以上版本。在專案根目錄執行。[模型產生器](models.py)只把變體及觀測頂層寫入 `build/soc/mmio-study/`，不修改 `rtl/`。

```sh
src=verification/soc/mmio_fifo
bash "$src/build.sh" --study
python3 "$src/check.py" --study
cmp build/soc/mmio-study/study.json "$src/study.json"
```

`--study` 要求重現指定的失敗模式和對照結果。在修正後的核心上應改用下列預設模式，只建置現行 RTL，遇到任一錯誤就傳回非零。目前預期全數通過。歷史對照與現行核心使用不同建置目錄，歷史模式須能以 Git 讀取 `070ef2f` 的 LSU。

```sh
bash verification/soc/mmio_fifo/build.sh
python3 verification/soc/mmio_fifo/check.py
cmp build/soc/mmio-study/safety.json verification/soc/mmio_fifo/safety.json
# 建置上述兩組模型後核對輸入和輸出
sha256sum --strict --quiet -c verification/soc/mmio_fifo/SHA256SUMS
```
