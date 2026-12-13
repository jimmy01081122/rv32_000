# 雙端裸機文字通訊原型

兩個獨立的 [RV32 E 核心](../../../docs/evidence/lsu-e-incoming-head-v1/README.md)加入[取指及 FENCE.I 修正](../../../experiments/soc-fetch-recovery-v1/README.md)後，各執行一份[裸機程式](../../../software/soc/text_pair/node.S)，有各自的 1 MiB RAM、程式計數器與 AXI4-Lite 主端。[測試頂層](text_node.sv)保留原生取指介面，所有資料請求經由[單筆交易橋接器](../../../rtl/soc/rv32_axil_bridge.sv)。[主機程式](pair.cpp)模擬從端及鏈路，在兩顆核心完成同一個上升緣後才轉送資料。只有 B 的韌體驗完完整字串和結尾零位元組後，才會執行回覆的 store。

採用[裝置讀取排序](../../../experiments/soc-mmio-order-v1/README.md)後重建。兩份韌體 ELF 不變，正常與背壓模式分別多用 58、80 拍。這是固定訊息的問答測試。韌體沒有 RTOS 依賴。尚未涵蓋任意文字輸入、重送、重連、可重用佇列或 3D UI。

## 暫用介面

| 位址 | 方向 | 行為 |
| --- | --- | --- |
| `0x40000000` | 寫 | 每次完整 32 位元寫入傳送低 8 位元，一輪最多 64 bytes，含結尾零位元組 |
| `0x40000100 + 4 × i` | 讀 | 接收槽 i，範圍 0 至 63。尚未收到為 0，收到為 `0x100 OR byte` |
| `0x10000000` | 寫 | 收件端韌體輸出已核對的文字，主機記錄供比對 |
| `0x10000004` | 寫 | 測試結束，0 成功，1 內容不符。紀錄中的 −1 表示尚未寫入 |

接收槽一旦寫入便保持到這輪測試結束，讀取不會清空資料，游標由韌體持有。[獨立 FIFO 測試](../mmio_fifo/README.md)已在暫用裝置頁驗證讀取即出列的行為。橋接器把 CPU 已接受的交易送到 AXI4-Lite，無法判定 CPU 投機狀態。測試位址尚未凍結為正式 SoC 配置。

## 重現與結果

在專案根目錄，以 Verilator 4.038、G++ 11.4.0、GNU Make 與 xPack RISC-V GCC 15.2.0 執行。若工具安裝在其他路徑，設定 `RISCV_CC` 與 `VERILATOR_ROOT`。輸出放在 `build/soc/text-pair/`。

```sh
bash verification/soc/text_pair/run.sh
sha256sum --strict --quiet -c verification/soc/text_pair/SHA256SUMS
```

[橋接器測試](bridge_test.cpp)涵蓋 144 筆寫入（16 種 WSTRB × 3 種 AW/W 順序 × OKAY、SLVERR、DECERR）和 3 筆讀取，檢查 CPU 端回應背壓，再測 AW、W 單獨接受後及讀取等待回應時的共同重置。這是定向測試，未完成全協定驗證。

| 模式 | 觀察結果 | 判定 |
| --- | --- | --- |
| normal | A 收到 `B: Hello A!`，B 收到 `A: Hello B!`，tick 632 | 通過 |
| stalled | 延遲讀寫回應、分開接受 AW 與 W，收件文字相同，tick 915 | 通過 |
| cut | 從開始即切斷鏈路，兩端等到模擬上限，沒有回覆 | 符合負向測試 |
| corrupt | A 送出的首個位元組被修改，B 回報 1，A 沒有收到回覆 | 符合負向測試 |

tick 是從 0 起算且包含 10 個 reset 週期的測試時鐘索引。20,000 是主機測試上限，韌體尚未實作逾時。切斷與修改案例驗證的是可觀測的失敗行為。與取指修正版本相比，橋接器、斷線和內容損壞輸出逐位元組相同。[結果摘錄](results.txt)
