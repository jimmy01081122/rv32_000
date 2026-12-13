# S1 · 裝置讀取的發射與退休順序

RTL `48eb160d7992e4deab24b299b7073735c26e4b17`，父版 `070ef2f`。CPU 輸入與[取指修正版](../soc-fetch-recovery-v1/README.md)的差異限於 [LSU](../../rtl/lsu/rv32_ooo_lsu.sv)。[實驗清單](manifest.json)另記錄相對於凍結 AP5B 基線的累積差異。

**結果**　讀取即出列的 FIFO 測試由 4/10 改善為 10/10。一般 RAM 測例仍能和較早的除法並行。固定核心週期、取指服務、取指間隔及資料服務均為 10 ns，19 項 Embench 與 8 項 FP32 各自的週期、ROI 剖析與記憶體稽核檔都和父版相同。雙端通訊原型需要額外的等待時間。

## 設計取捨

整數發射時有效位址尚未算出。先前[對照](../../verification/soc/mmio_fifo/README.md)讓所有讀取在發射前等到 ROB 隊首，普通 RAM 的首次讀取從第 20 拍延至第 55 拍。另一個實驗在 EX0 原地等候，導致較舊指令無法前進。本版採用獨立暫存，讓較舊指令可以繼續執行。

1. **分類與例外**　原型資料埠暫用 `0x40000000–0x40000fff`。此頁涵蓋既有兩台裝置的測試位址。AXI4-Lite 的讀取沒有位元組遮罩，原型限定自然對齊的 32 位元讀寫。未對齊先報原因碼 4／6，其餘非法寬度報 5／7。未送出即被拒絕的存取不觸發周邊。SIM_EXIT 等舊模擬器出口保留原規則。
2. **暫存與取消**　裝置讀取在 AGU 算出位址後離開 EX0。每個 ROB 槽位保留一筆完整 tag、頁內字偏移與目的暫存器資訊。用 16 個獨立位置處理較年輕讀取先到的情況。單一暫存位置可能被它占住，較舊讀取便無法取得位置。ROB 回復會清空未發出的有效位元。
3. **對外授權**　裝置讀取禁止從 store 轉送。僅允許有效、未完成、無例外且完整 tag 相符的隊首 load 送出。已受背壓的 RAM 請求保有優先權，待交易及回應緩衝排空後才能發出裝置讀取。交握時把擁有權轉交既有的單筆外部交易紀錄。裝置寫入沿用隊首授權與回應確認。
4. **精確例外**　原 SQ 對未對齊的 store 會直接確認退休。以同一份韌體在父版測 `0x40000003` 與 `0x80001001` 都出現此現象。現在透過 LSU 完成通道把本地 store 錯誤送回 ROB，不確認成功退休。裝置與 RAM 的未對齊寫入均已覆蓋。

## 實測與限制

| 項目 | 觀測 |
| --- | --- |
| [原生資料埠](../../verification/soc/device_order/README.md) | 一般與斷言建置各 8 項分支、40 項例外、1 項混合測試均通過，兩者結果相同 |
| [LSU 接腳](../../verification/soc/device_order/device_test.cpp) | 49,491 拍，8,192 筆逆序讀取，覆蓋完整標籤重用、同拍送出與暫存、RAM 背壓、取消與重置 |
| [FIFO](../../verification/soc/mmio_fifo/safety.json) | 有效與取消分支、同址先寫後讀、不同就緒順序、普通 RAM 各兩種時序，10/10 |
| [雙端裸機通訊](../../verification/soc/text_pair/README.md) | 正常問答完成拍號 574 → 632，背壓 835 → 915。切斷與內容損壞均抑制回覆。橋接器 147 筆與 3 個交易中重置測試通過 |
| [既有 CPU 回歸](review.json) | 18 項指令、18 項 Spike、48 項 LSU 介面、58 項固定時間測試、3,400 筆有限值 FMA 及 3,629 筆 FP32 輸出通過 |
| 其他回歸 | 兩份建置各 48 項取指測試、54 項變動時序 Spike、22 項原 LSU 接腳案例及 5 組配對波形通過 |
| 結構檢查 | Verilator lint、sv2v 0.0.12、Yosys 0.9 階層與攤平檢查通過，未見鎖存器或組合迴路，保留父版相同的 25 則警告 |

原型只為指定資料頁提供裝置語意。未實作正式位址解碼、全域記憶體屬性、外部中斷、DMA 或快取一致性。未定義其他位址的裝置副作用。周邊接受交易後已發生的動作不能由 CPU 撤銷，讀／寫錯誤的副作用須逐裝置規範。現有取指埠與資料埠分開，正式互連還須禁止取指到達周邊。這次沒有重跑實體設計，新增暫存的面積、時序和功耗尚未量測。回歸範圍不構成完整 ISA 或 AXI 協定認證。

## 複核與重建

[精簡封存](../../docs/evidence/soc-mmio-order-v1/functional.tar.gz)保留建置紀錄、執行檔、工作負載與核心功能證據。於原記錄路徑 `/workspace/rv32_000` 的乾淨副本中使用 Python 3.10 以上版本。另需保留父版的[封存](../../docs/evidence/soc-fetch-recovery-v1/functional.tar.gz)。[複核程式](../../scripts/review_soc_regression.py)核對建置、測試輸入、命令、原始輸出、數值及父版逐項週期。

```sh
e=experiments/soc-mmio-order-v1
d=docs/evidence/soc-mmio-order-v1
(cd "$d" && sha256sum --strict --quiet -c SHA256SUMS)
tar xzf "$d/functional.tar.gz"
PYTHONPATH=scripts python3 "$e/review.py" > build/review-mmio.json
cmp "$e/review.json" build/review-mmio.json
```

完整重建請用另一份乾淨工作樹，依[父版重建步驟](../soc-fetch-recovery-v1/README.md#重新建置與量測)還原 18 份定向 ELF 及 27 項 AP5B 輸入。使用 Verilator 4.038、G++ 11.4.0、xPack RISC-V GCC 15.2.0 與 Spike 1.1.0。用驗證提交重建時，執行時間與提交雜湊會改變，以功能、數值與逐項週期核對。所有命令在專案根目錄執行。

```sh
e=experiments/soc-mmio-order-v1
b=build/$e
m="$e/manifest.json"
CPU_EXPERIMENT=soc-mmio-order-v1 python3 scripts/test_experiment_contract.py
python3 scripts/build_experiment_sim.py --experiment "$m" --out "$b/build-v1" --jobs 2
python3 scripts/qualify_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/qualification-v1"
python3 scripts/measure_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/measurement-10000ps-v1" --period-ps 10000 --jobs 2
PYTHONPATH=scripts python3 "$e/review.py"
bash verification/soc/device_order/run.sh
bash verification/soc/mmio_fifo/build.sh
python3 verification/soc/mmio_fifo/check.py
bash verification/soc/text_pair/run.sh
sha256sum --strict --quiet -c verification/soc/text_pair/SHA256SUMS
```

舊版負向對照見 [FIFO 重現步驟](../../verification/soc/mmio_fifo/README.md#重現)。結構檢查沿用 C 的 [Yosys 程序](../lsu-c-head-v1/structural.ys)，僅替換輸入檔名。

```sh
python3 scripts/lower_baseline_rtl.py --experiment "$m" --out "$b/rtl.v"
sed "s|build/experiments/lsu-c-head-v1/lowering/C.v|$b/rtl.v|" experiments/lsu-c-head-v1/structural.ys > "$b/check.ys"
yosys -s "$b/check.ys"
```
