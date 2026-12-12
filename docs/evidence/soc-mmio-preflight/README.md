# 裝置存取前測 · E 的錯誤路徑讀取

2026-12-12。以 [CPU E 的兩個已驗證模擬器](../lsu-e-incoming-head-v1/review.json)執行同一組 RV32IM 測試，未更動 RTL。測試位址 `0x40000000` 是無周邊的觀測點，尚未分配為正式 MMIO。這裡檢查原生資料埠，AXI4-Lite 橋接器尚未實作。

[測試程式](../../../verification/soc/mmio_order.S)用 DIVU 結果延後分支判定，令分支後的讀或寫操作在兩種情境下分別退休或被取消。[檢查程式](../../../verification/soc/check_mmio_order.py)從 VCD 取上升緣前的握手訊號，以記憶體稽核計數和完整退休 PC 序列交叉核對。CPU 與記憶體服務設定各 10 ns，資料埠分別每拍和每四拍允許接受請求。模擬結束用的 SIM_EXIT 寫入另行核對。

| 操作 | 退休次數 | 每拍可接受時的交易數 | 每四拍可接受時的交易數 | 裝置語意 |
| --- | ---: | ---: | ---: | --- |
| 有效讀取 | 1 | 1 | 1 | 符合 |
| 被取消的讀取 | 0 | 1 | 1 | **不符合** |
| 有效寫入 | 1 | 1 | 1 | 符合 |
| 被取消的寫入 | 0 | 0 | 0 | 符合 |

[一般建置](normal.json)與[斷言建置](assert.json)各八項結果一致。錯誤路徑的讀取已被接受，取消指令無法撤回外部讀取副作用。若直接接讀取即出列的周邊，可能遺失輸入。這項測試未實際移除 FIFO 資料，也不構成完整的記憶體順序驗證。

## 重現

於專案根目錄使用 xPack GNU RISC-V GCC 15.2.0。可從 E 的已提交封存只抽出執行檔到暫存目錄。若使用其他編譯器，ELF 雜湊可能改變。

```bash
set -eu
ref=docs/evidence/lsu-e-incoming-head-v1
out=$(mktemp -d)
base=build/experiments/lsu-e-incoming-head-v1/build-v1
(cd "$ref" && sha256sum --strict --quiet -c SHA256SUMS)
for variant in normal assert; do
    sim="$base/sim-$variant/rv32_ooo_sim"
    tar xzf "$ref/functional.tar.gz" -C "$out" "$sim"
    python3 verification/soc/check_mmio_order.py --sim "$out/$sim" --out "$out/$variant" --expect legacy-e
    cmp "$out/$variant/summary.json" "docs/evidence/soc-mmio-preflight/$variant.json"
done
```

預設的 `--expect safe` 在 E 上會返回非零退出碼並列出兩項違規。`--expect legacy-e` 僅用於核對已知缺口。後續整合測試要對已定義的裝置位址與真實周邊副作用進行檢查，不能把重現舊行為當成裝置驗收通過。
