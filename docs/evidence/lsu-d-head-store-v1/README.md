# D 隊首 store 實驗

D 把符合條件的 store 提早一拍送往資料記憶體。27 項同頻比較顯示，Embench 對 C 的加速為 **1.001250×**，FP32 為 **0.999952×**。兩個家族相對原始基線仍低於 1.20×。資料採用相同的 27 個 ELF、100 MHz CPU、固定 10 ns 記憶體服務，以及 FP32 的 fast 融合設定。[逐項審查](review.json)

| 家族 | C／原始基線 | D／原始基線 | D／C |
| --- | ---: | ---: | ---: |
| Embench 19 項 | 1.079442× | 1.080791× | 1.001250× |
| FP32 八項 | 1.111306× | 1.111253× | 0.999952× |
| FP32 DSP | 1.113207× | 1.093253× | 0.982075× |
| FP32 矩陣／ML | 1.109408× | 1.129548× | 1.018154× |

相對 C，21 項週期減少、1 項持平、5 項增加。GEMM 由 123,372 拍降到 115,490 拍，PID 由 7,237 拍升到 7,742 拍，picojpeg 增加 46,969 拍。CRC32 等待 store 確認減少 174,253 拍，等待整數指令增加 174,079 拍，等待整數 load 增加 169 拍，整體只省 5 拍。這些差額都來自同一組互斥週期分類。

## 正確性與重播

量測來源為 `cc1772a339b67451e3640effab9ba1ed5582eefe`，CPU RTL 與 `66c09cc` 相同。C、D 各通過 69 個 LSU 接腳控制，兩版都拒絕對方的發送時序。已核對 18 個定向程式、18 個 Spike 差分、48 個 LSU 案例、58 個固定時間案例、3,400 筆有限值 FMA，以及全套工作負載的 3,629 個 FP32 數值。27 項逐 PC 退休工作量與 C 及原始基線相符。sv2v 與展平後的 Yosys 檢查確認 0 個組合迴路。

每個階段與工作負載獨立封存。解壓時資料會落在 repo 的 `build/`。在乾淨的 `/workspace/rv32_000` 工作副本中，可用下列命令重播同頻審查。C 的封存提供共用 ELF、定向測試與參考 profiles。實體報告使用獨立的標準元件與時序流程。

```sh
python3 experiments/lsu-load-arb-v1/verify_archive.py docs/evidence/lsu-c-head-v1
tar -xzf docs/evidence/lsu-c-head-v1/functional.tar.gz
dir=docs/evidence/lsu-d-head-store-v1
for arc in "$dir"/*.tar.gz "$dir"/embench/*.tar.gz "$dir"/fp32/*.tar.gz; do tar -xzf "$arc"; done
python3 experiments/lsu-d-head-store-v1/review.py --output build/d-reviewed.json
cmp build/d-reviewed.json "$dir/review.json"
```
