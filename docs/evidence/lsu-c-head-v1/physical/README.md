# C 與 D 的同流程實體比較

C 的最短實測合格週期為 **9.8 ns**，D 為 **9.9 ns**。D 的隊首 store 提前發送使全核心標準元件面積增加 **86.12 µm²（+0.402%）**。在 100 MHz 慢角，兩版各自的最差 setup 餘裕相差 **128.52 ps**，限制時脈的訊號從基底運算元的 bit 7 移到立即數的 bit 0。[完整比較數據](comparison.json)

| 指標 | C | D |
| --- | ---: | ---: |
| 100 ps 格點上最短通過三角的週期 | 9.8 ns（102.04 MHz） | 9.9 ns（101.01 MHz） |
| 該週期 SS setup 餘裕 | +72.29 ps | +43.77 ps |
| 再縮短 100 ps 的 SS setup 餘裕 | −27.71 ps | −56.23 ps |
| 標準元件數 | 173,462 | 173,835 |
| 標準元件面積 | 21,442.72 µm² | 21,528.84 µm² |
| 面積／原始基線 | 0.971088× | 0.974989× |
| 100 MHz Embench 19 項／原始基線 | 1.079442× | 1.080791× |
| 100 MHz FP32 八項／原始基線 | 1.111306× | 1.111253× |

面積基線為 22,081.12 µm²，兩版都符合 ≤1.10×。效能表沿用 CPU 週期 10 ns、指令及資料記憶體服務時間各 10 ns 的完整量測。D 對 C 的 Embench 變化為 +0.125%，FP32 為 −0.0048%。兩個家族都仍低於 1.20× 的目標。C 的 9.8 ns 數字來自靜態時序分析，本輪工作負載比較採 100 MHz。[C 的 27 項成績](../README.md) · [D 的 27 項與記憶體取樣紀錄](../../lsu-d-head-store-v1/README.md)

## 10 ns 的全核心時序

| 製程角 | C 最差 setup | D 最差 setup | C 最差 hold | D 最差 hold |
| --- | ---: | ---: | ---: | ---: |
| SS | +272.29 ps | +143.77 ps | +71.45 ps | +71.32 ps |
| TT | +3,124.79 ps | +3,049.65 ps | +40.02 ps | +40.02 ps |
| FF | +4,702.34 ps | +4,660.57 ps | +6.10 ps | +9.22 ps |

C 的 SS 最長路徑從 `int_ex0_req_q[71]`（`operand0[7]`）到 `dmem_req_addr[17]`。D 的 SS 最長路徑從 `int_ex0_req_q[190]`（`uop.imm[0]`）到 `dmem_req_addr[7]`。兩者起點都是整數 EX0 的執行請求暫存器。位址產生單元將這兩個欄位所屬的基底運算元與立即數相加。[執行請求型別](../../../../rtl/pkg/rv32_ooo_types.sv) · [位址加法](../../../../rtl/execute/int/rv32_ooo_int_execute.sv) · [C 三角原始報告](timing-global-route.tar.gz) · [C 相鄰週期試驗](clock-boundary.tar.gz)

## 固定起點與輸出位元的交叉測量

先在 SS、10 ns 下，各取 C、D 在五組記憶體請求輸出上的最差路徑。再將這十組起訖接腳各自在兩版最終繞線資料庫重測。下表為 setup 餘裕，差值採 D 減 C。正值代表 D 在該組起訖有較多餘裕。[C 逐級報告](paired-SS-C.tar.gz) · [D 逐級報告](paired-SS-D.tar.gz)

| EX0 起點 | 記憶體請求輸出 | C（ps） | D（ps） | 差值（ps） |
| --- | --- | ---: | ---: | ---: |
| `operand0[7]` | `addr[17]` | 272.29 | 294.20 | +21.91 |
| `operand0[7]` | `wdata[11]` | 361.72 | 314.12 | −47.60 |
| `operand0[7]` | `byte_en[2]` | 398.55 | 406.96 | +8.41 |
| `operand0[7]` | `valid` | 389.81 | 434.08 | +44.27 |
| `operand0[7]` | `wen` | 391.42 | 484.55 | +93.13 |
| `imm[0]` | `addr[7]` | 329.78 | 143.77 | −186.01 |
| `imm[0]` | `wdata[27]` | 419.66 | 182.87 | −236.79 |
| `imm[0]` | `byte_en[1]` | 459.84 | 275.68 | −184.16 |
| `imm[0]` | `valid` | 446.27 | 320.42 | −125.85 |
| `imm[0]` | `wen` | 447.88 | 370.90 | −76.98 |

在 `imm[0] → addr[7]` 上，D 的暫存器輸出到達時間晚 **81.98 ps**，由 553.53 增至 635.51 ps。從暫存器輸出到記憶體埠的資料延遲增加 **104.03 ps**，由 7,966.69 增至 8,070.72 ps。兩項合計正好解釋少掉的 **186.01 ps** setup 餘裕。另一條 `operand0[7] → addr[17]` 的暫存器輸出提早 53.88 ps，資料延遲增加 31.97 ps，結果是餘裕增加 21.91 ps。

在五條 `imm[0]` 路徑的共同區段，從暫存器輸出到最後共用接腳的延遲，在 C 為 7,690.99 ps（`wire20560/Y`），在 D 為 7,587.28 ps（`place12816/Y`）。由各自的最後共用接腳到 `addr[7]`，延遲從 275.70 增至 483.44 ps，增加 **207.74 ps**。這是下一次查看 AGU／LSU 輸出選擇邏輯時可直接追蹤的區段。兩個共用接腳屬於不同網表，量到的差異包含映射、時鐘樹、擺置與繞線的共同影響。

## 決策與重播

建議以 **C、100 MHz** 作為下一輪的架構比較基準。C 在該頻率有較多 setup 餘裕，面積也較小。D 的同頻總收益有限，GEMM 與 PID 的結果方向相反。以兩類效能各達 1.20× 為目標，下一步可在 C 對照整數與 FP32 的隊首等待和 load 資料就緒時刻，挑選能實際減少兩類總週期的候選。若繼續研究 D 的 store 捷徑，優先檢視最後共用接腳到位址及寫入資料輸出的選擇邏輯。[逐項週期差](../../lsu-d-head-store-v1/review.json)

C 的量測來源為 `47c18f98093e3c5bcadbe26114fca7f249cf6bbe`，D 為 `cc1772a339b67451e3640effab9ba1ed5582eefe`。兩版共用 ASAP7 RVT、固定 FPU 網表、TT 5,500 ps 合成約束、TT 14,000 ps 建置約束、40 ps hold 修正及 ready 輸入緩衝。每個 corner 以獨立 OpenROAD 程序還原最終 global-route 資料庫並估算寄生。面積涵蓋整個核心的標準元件，外部 RAM 排除在量測邊界之外。[實體流程](../../../../experiments/lsu-c-head-v1/README.md) · [交叉審查程式](../../../../experiments/lsu-c-head-v1/compare_physical.py)

以下命令在 repo 根目錄執行。使用空白目錄還原 C、D 封存後，交叉審查產出的 JSON 可與提交版本逐位元組核對。

```sh
c=docs/evidence/lsu-c-head-v1/physical
d=docs/evidence/lsu-d-head-store-v1/physical
(cd "$c" && sha256sum --strict --quiet -c SHA256SUMS)
(cd "$d/.." && sha256sum --strict --quiet -c SHA256SUMS)
replay=$(mktemp -d)
for bundle in mapping-v1 grt eco guard timing-global-route clock-boundary; do
    tar -xzf "$c/$bundle.tar.gz" -C "$replay"
    tar -xzf "$d/$bundle.tar.gz" -C "$replay"
done
for bundle in lowering paired-SS-C paired-SS-D; do tar -xzf "$c/$bundle.tar.gz" -C "$replay"; done
b="$replay/build/experiments"
python3 experiments/lsu-c-head-v1/compare_physical.py --c "$b/lsu-c-head-v1" --d "$b/lsu-d-head-store-v1" --output "$replay/comparison.json"
cmp "$replay/comparison.json" "$c/comparison.json"
```
