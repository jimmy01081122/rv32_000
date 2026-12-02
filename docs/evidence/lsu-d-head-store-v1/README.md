# D 隊首 store 實驗

D 把符合條件的 store 提早一拍送往資料記憶體。27 項同頻比較顯示，Embench 對 C 的加速為 **1.001250×**，FP32 為 **0.999952×**。兩個家族相對原始基線仍低於 1.20×。資料採用相同的 27 個 ELF、100 MHz CPU、固定 10 ns 記憶體服務，以及 FP32 的 fast 融合設定。[逐項審查](review.json)

| 家族 | C／原始基線 | D／原始基線 | D／C |
| --- | ---: | ---: | ---: |
| Embench 19 項 | 1.079442× | 1.080791× | 1.001250× |
| FP32 八項 | 1.111306× | 1.111253× | 0.999952× |
| FP32 DSP | 1.113207× | 1.093253× | 0.982075× |
| FP32 矩陣／ML | 1.109408× | 1.129548× | 1.018154× |

相對 C，21 項週期減少、1 項持平、5 項增加。GEMM 由 123,372 拍降到 115,490 拍，PID 由 7,237 拍升到 7,742 拍，picojpeg 增加 46,969 拍。CRC32 等待 store 確認減少 174,253 拍，等待整數指令增加 174,079 拍，等待整數 load 增加 169 拍，整體只省 5 拍。這些差額都來自同一組互斥週期分類。

## 最短通過週期的實際執行時間

D 在 9.9 ns（101.01 MHz）通過三角 global-route 時序後，用相同的 27 個 ELF 重跑。下表以原始 CPU 在 10 ns 的耗時為分子，D 在指定週期的耗時為分母。每項耗時由實測 ROI 拍數乘上該次的 CPU 週期得到。FP32 採 DSP 與矩陣／ML 各半權重。[9.9 ns 逐項審查](review-9900ps.json) · [原始量測與記憶體稽核](measurement-9900ps.tar.gz)

| 相對原始基線的執行時間加速比 | D 於 10 ns | D 於 9.9 ns | 規劃目標 |
| --- | ---: | ---: | ---: |
| Embench 19 項 | 1.080791× | 0.737960× | ≥1.20× |
| FP32 八項 | 1.111253× | 0.704541× | ≥1.20× |

指令與資料記憶體的服務時間均固定為 10 ns。CPU 在第一個到期或之後的時脈邊緣取樣。在 10 ns 時剛好等一拍，在 9.9 ns 時要等兩拍。27 份 9.9 ns 稽核的最短及最長回應時間，指令埠與資料埠皆為 19.8 ns。全部工作負載的逐 PC 退休指令與次數和 C 及原始基線一致，FP32 通過 3,629 個數值檢查。

本輪面積達標，兩個家族在兩種實測工作點都未達 1.20×。建議保留 D 作實驗，以 C 為同頻架構對照。下一步先補 C 的同流程 global-route，再比對 C、D 的共用位址與請求選擇路徑，釐清新增 store 捷徑的時序代價。

## 正確性與重播

量測來源為 `cc1772a339b67451e3640effab9ba1ed5582eefe`，CPU RTL 與 `66c09cc` 相同。C、D 各通過 69 個 LSU 接腳控制，兩版都拒絕對方的發送時序。已核對 18 個定向程式、18 個 Spike 差分、48 個 LSU 案例、58 個固定時間案例、3,400 筆有限值 FMA，以及全套工作負載的 3,629 個 FP32 數值。27 項逐 PC 退休工作量與 C 及原始基線相符。sv2v 與展平後的 Yosys 檢查確認 0 個組合迴路。

每個階段與工作負載獨立封存。解壓時資料會落在 repo 的 `build/`。在乾淨的 `/workspace/rv32_000` 工作副本中，可用下列命令重播同頻審查。C 的封存提供共用 ELF、定向測試與參考 profiles。實體報告使用獨立的標準元件與時序流程。

```sh
python3 experiments/lsu-load-arb-v1/verify_archive.py docs/evidence/lsu-c-head-v1
tar -xzf docs/evidence/lsu-c-head-v1/functional.tar.gz
dir=docs/evidence/lsu-d-head-store-v1
(cd "$dir" && sha256sum --quiet -c SHA256SUMS)
for arc in "$dir"/*.tar.gz "$dir"/embench/*.tar.gz "$dir"/fp32/*.tar.gz; do tar -xzf "$arc"; done
python3 experiments/lsu-d-head-store-v1/review.py --output build/d-reviewed.json
cmp build/d-reviewed.json "$dir/review.json"
```

## 實體時序與面積

同一份 ASAP7 RVT 全核心 global-route 資料庫在 TT 完成佈局、hold 修正與重新繞線，再用 SS、TT、FF 各自還原繞線並估算寄生。標準元件共 173,835 個，面積 **21,528.84 µm²**。原始基線為 22,081.12 µm²，D 為其 **0.974989×**，符合 ≤1.10× 的面積目標。外部 RAM 排除在面積之外。下列數字屬 global-route 研究結果。[實體審查](physical/review.json) · [最終繞線資料庫與接線檢查](physical/guard.tar.gz)

| 製程角 | 10 ns setup 餘裕 | 10 ns hold 餘裕 | 9.9 ns setup 餘裕 | 9.8 ns setup 餘裕 |
| --- | ---: | ---: | ---: | ---: |
| SS | +143.77 ps | +71.32 ps | +43.77 ps | −56.23 ps |
| TT | +3,049.65 ps | +40.02 ps | +2,949.65 ps | +2,849.65 ps |
| FF | +4,660.57 ps | +9.22 ps | +4,560.57 ps | +4,460.57 ps |

在 100 ps 格點上，三角都通過的最短實測週期為 **9.9 ns（101.01 MHz）**。三個週期的 hold 餘裕相同，約束完整性與電氣違規報告均為空。FF 的最短 hold 路徑從同步重置輸入 `rst` 到 `u_rename.int_rrat[1][3]`。最終 global route 的壅塞報告列出 0 overflow，天線檢查回報 0 個 net 與 pin 違規。[10 ns 完整時序報告](physical/timing-global-route.tar.gz) · [9.8 與 9.9 ns 原始報告](physical/clock-boundary.tar.gz)

SS 最長 setup 路徑從整數 EX0 的執行請求暫存器 `int_ex0_req_q[190]` 到記憶體請求位址 `dmem_req_addr[7]`。第 190 位對應 `uop.imm[0]`，是位址加法的立即數最低位元。SS 各請求輸出中，位址、寫入資料、byte enable、valid 和寫入控制的最差路徑均由此位元起跑。[整數位址計算](../../../rtl/execute/int/rv32_ooo_int_execute.sv) · [LSU 輸出仲裁](../../../rtl/lsu/rv32_ooo_lsu.sv)

| SS 請求輸出 | 10 ns 最小 setup 餘裕 |
| --- | ---: |
| `dmem_req_addr[7]` | +143.77 ps |
| `dmem_req_wdata[27]` | +182.87 ps |
| `dmem_req_byte_en[1]` | +275.68 ps |
| `dmem_req_valid` | +320.42 ps |
| `dmem_req_wen` | +370.90 ps |

五條路徑在 SS 角從發射暫存器輸出（635.51 ps）共用邏輯到 `place12816/Y`（8,222.79 ps），此後到最慢的位址輸出只剩 483.44 ps。若下一輪主攻時脈，優先追查這段共用的 AGU／LSU 請求選擇邏輯。接腳報告中的 `unknown field nets` 是這版 OpenSTA 對額外顯示欄位的提示，逐級 cell pin、fanout、到達時間與 slack 仍可直接核對。[逐級路徑](physical/timing-global-route.tar.gz)

實體封存已在空白目錄解壓，重跑審查所得 JSON 與提交結果逐位元組一致。同頻功能封存也已獨立重播並得到相同結果。[實體審查程式](../../../experiments/lsu-d-head-store-v1/review_physical.py) · [功能審查程式](../../../experiments/lsu-d-head-store-v1/review.py)
