# Cache 整合前的 CPU 介面測試

在尚未接 Cache 的原生指令埠上，分別測試 [E](../../../docs/evidence/lsu-e-incoming-head-v1/review.json) 與[修正後的核心](../../../experiments/soc-fetch-recovery-v1/README.md)。兩版各自的一般建置與斷言建置得到相同的通過、失敗分布。下表按單一建置列出失敗例數。

| 測試 | E | 修正後 |
| --- | ---: | ---: |
| 原始 12 例 | 6 | 0 |
| 擴充為 48 例，含原始案例 | 27 | 0 |

[檢查器](check.py)讀取 ELF 的指令字與預期路徑，核對到退出 store 為止的退休 PC 和指令字。另要求 SIM_EXIT 恰好一次、狀態為零且沒有意外 trap。有些錯誤路徑指令會被後續運算覆寫，即使最終狀態為零也可能從退休序列發現問題。

## 原始問題與修正

[原始程式](probe.S)固定核心週期、取指請求間隔及資料回應為 10 ns，將取指回應延遲分別設為 1、2、3、4 拍。

- **取指重導**。分支目標 `0x80000030` 應退休 `0x00150513`。E 在延遲 3、4 拍時分別退休 `0x00800513`、`0x00600513`，對應被跳過的指令。重導時 E 清空了取指追蹤佇列，但[記憶體模型](../../../sim/tb/sim_main.cpp)仍會依序回覆所有已接受的請求。[修正後的前端](../../../rtl/frontend/rv32_ooo_frontend.sv)保留這些請求占用的槽位，清除有效路徑標記，按序消耗舊回應。重導同拍若有交握也要計入，受背壓的舊位址維持到交握為止。
- **FENCE.I**。E 在四種延遲下都把 `mstatus` 從 `0x1800` 改成 `0x1880`。對照組 FENCE 維持原值。[ROB](../../../rtl/rob/rv32_ooo_rob.sv)讓 FENCE.I 和 MRET 共用重導訊號。[核心](../../../rtl/core/rv32_ooo_core.sv)現在另檢查退休操作，只有 MRET 會觸發 [CSR](../../../rtl/csr/rv32_ooo_csr.sv) 的中斷狀態恢復。

## 擴充覆蓋

- `--extended` 增加[中斷狀態測試](status.S)與[修改程式碼後重新取指](refetch.S)。分別驗證 MIE／MPIE 四種初值在 FENCE.I 後不變、真正的 MRET 恢復狀態並跳過錯誤指令，以及 FENCE.I 後下一個 PC 執行更新過的指令字。六個程式各跑八組時序。額外四組的取指延遲、取指間隔、資料延遲以拍為單位，分別為 (2,4,3)、(5,3,2)、(9,1,3)、(13,7,5)。
- [前端接腳測試](fetch_test.cpp)使用固定種子 `0x52463332`，停用預測器訓練。獨立記錄已接受的請求和預期解碼序列，比對 PC、指令字、世代與取指錯誤。起始四筆回應延後到連續 16 次重導後才送達，檢驗 4 位元世代號回繞。其餘週期隨機加入重導、錯誤、請求背壓、回應空拍與解碼停頓。
- [延遲 Spike 比對](delayed_spike.sh)沿用 18 個定向測試和專案的退休序列比較器。資料回應固定 3 拍，取指延遲與間隔分別採 (3,1)、(4,1)、(9,4)。

測試要求指令回應依序返回，最早在接受請求的下一拍返回。尚未涵蓋實體快取失效、未完成的 Cache Line 填入及多核心指令同步。

## 重現

在專案根目錄執行。使用 Verilator 4.038、G++ 11.4.0、xPack RISC-V GCC 15.2.0、GNU objcopy 及 Spike 1.1.0。可用 `RISCV_CC` 和 `RISCV_OBJCOPY` 指定交叉編譯器與 objcopy 路徑。先依[實驗步驟](../../../experiments/soc-fetch-recovery-v1/README.md)建置。若要核對失敗對照組，可依 [E 封存抽取步驟](../../../docs/evidence/soc-mmio-preflight/README.md)替換模擬器，檢查器在失敗時會返回非零。

```sh
src=verification/soc/cache_preflight
base=build/experiments/soc-fetch-recovery-v1/build-v1
out=build/soc/cache-preflight
for mode in normal assert; do
    python3 "$src/check.py" --extended --sim "$base/sim-$mode/rv32_ooo_sim" --out "$out/$mode"
done
bash "$src/run_fetch.sh"
bash "$src/delayed_spike.sh" "$base/sim-assert/rv32_ooo_sim" "$out/spike"
```
