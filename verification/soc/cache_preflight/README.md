# Cache 整合前的 CPU 介面測試

2026-12-13。使用 [CPU E 的一般與斷言建置](../../../docs/evidence/lsu-e-incoming-head-v1/review.json)，兩份執行檔的 SHA-256 與封存相符。這裡測試尚未接 Cache 的原生取指埠。核心週期、取指請求間隔及資料回應均為 10 ns，只改變取指回應延遲。

[程式](probe.S)把結果寫至模擬器的 SIM_EXIT。[檢查器](check.py)要求結果為零，並從 ELF 的 .text 逐筆核對到預期退出 store 為止的退休 PC 與指令字。兩種建置各跑 12 例，逐例退休軌跡相同。下表為實測退出值，非零表示失敗。

| 情境 | 1 拍 | 2 拍 | 3 拍 | 4 拍 |
| --- | ---: | ---: | ---: | ---: |
| FENCE 前後 MIE／MPIE 變化量（XOR） | 0 | 0 | 0 | 0 |
| FENCE.I 前後 MIE／MPIE 變化量（XOR） | 128 | 128 | 128 | 128 |
| 分支跳過八筆寫入後的 a0 | 0 | 0 | 8 | 7 |

- **取指重導**。分支目標 `0x80000030` 應退休 `0x00150513`。延遲 3、4 拍時，該位置分別退休 `0x00800513`、`0x00600513`，對應被跳過的指令。[前端](../../../rtl/frontend/rv32_ooo_frontend.sv)在重導時清空取指追蹤佇列，[測試平台](../../../sim/tb/sim_main.cpp)會保留已接受的請求。回應沒有 ID，重導前的回應可能配到新 PC。建議保留舊請求的追蹤資訊，按序消耗並丟棄舊回應，包含重導同拍交握。驗收再加入變動延遲、背壓與連續重導。
- **FENCE.I**。退休前後 `mstatus` 從 `0x1800` 變為 `0x1880`。[ROB](../../../rtl/rob/rv32_ooo_rob.sv)讓 FENCE.I 和 MRET 共用 `mret_valid`，核心將訊號傳到 [CSR](../../../rtl/csr/rv32_ooo_csr.sv)，因而執行了 MRET 的狀態更新。建議分開管線重導與真實 MRET 的 CSR 寫入。需另驗其他 MIE／MPIE 初值和真實 MRET。未來加入快取後仍須驗證程式碼修改、未完成的填入與指令失效。

這些結果足以確認兩個定向失敗案例，未涵蓋所有延遲、例外或完整的指令同步語意。

## 重現

在專案根目錄執行。使用 xPack RISC-V GCC 15.2.0 及 GNU objcopy，可用 `RISCV_CC` 和 `RISCV_OBJCOPY` 指定路徑。若無本地建置，可依 [E 的封存抽取步驟](../../../docs/evidence/soc-mmio-preflight/README.md)取出兩份執行檔。每次檢查 E 會列出 `6/12 failed` 並以狀態 1 結束，修正後應為 0 例失敗。

```sh
base=build/experiments/lsu-e-incoming-head-v1/build-v1
python3 verification/soc/cache_preflight/check.py --sim "$base/sim-normal/rv32_ooo_sim" --out build/soc/cache-preflight/normal
python3 verification/soc/cache_preflight/check.py --sim "$base/sim-assert/rv32_ooo_sim" --out build/soc/cache-preflight/assert
```
