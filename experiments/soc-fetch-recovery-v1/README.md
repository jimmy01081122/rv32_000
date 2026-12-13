# 修正延遲取指與 FENCE.I 的回歸

目標是在保留 E 的 LSU 與執行單元行為下，修正原生指令埠重導後的回應配對，以及 `FENCE.I` 意外寫入中斷狀態。RTL 版本為 `8f73048`，直接父版為 `64f1abb`。相對於父版，RTL 只變更 `rv32_ooo_frontend.sv` 和 `rv32_ooo_core.sv`。清單中的其餘 RTL 差異來自 E 相對於原 AP5B 的既有變更。

## 結果

| 項目 | 結果 |
| --- | --- |
| Embench 19 項、FP32 8 項 | 27/27 通過，各項週期、ROI profile 與記憶體稽核檔皆與 E 相同 |
| FP32 輸出 | 3,629 筆均符合凍結容差 |
| 核心功能 | 18 項指令、18 項 Spike、48 項 LSU 介面、58 項固定時間測試、3,400 筆有限值 FMA 均通過 |
| LSU 補充檢查 | 22 組接腳案例及 5 組波形核對通過 |
| RTL 結構 | Verilator lint 通過。Yosys 0.9 階層與攤平檢查通過，未發現鎖存器或組合迴路，保留與 E 相同的 25 則警告 |

本輪只涵蓋專案既有的回歸範圍及下列新增案例，未做完整 ISA 與 IEEE-754 認證。

## 介面與覆蓋

[整合前測與重現方式](../../verification/soc/cache_preflight/README.md)記錄原始失敗、時序矩陣、退休比對及接腳測試。一般與斷言兩份模擬器各自執行相同的 48 例，E 各失敗 27 例，修正後各 48 例通過，兩份新建置所有個案的退休紀錄逐檔相同。另有 54 組變更記憶體時序的 Spike 比對。

前端接腳測試執行 100,000 拍，共 9,121 次重導。其中 3,296 次同拍接受請求及回應，2,651 次有請求受背壓。共丟棄 17,437 筆過期回應，包含 926 筆錯誤回應及四筆跨越世代號回繞的回應。此處直接驅動前端接腳，不代表應用程式中的重導比例。

[雙端文字原型](../../verification/soc/text_pair/README.md)的橋接器測試、兩份 ELF 及四種模式的結果與原紀錄一致。[裝置順序前測](../../docs/evidence/soc-mmio-preflight/README.md)仍能重現被取消的 load 送到資料埠，這次沒有修改 LSU。實作 Cache 後需另測失效、未完成填入與同步。

## 複核原始量測

[封存](../../docs/evidence/soc-fetch-recovery-v1/functional.tar.gz)包含兩份執行檔與建置紀錄、定向測試 ELF、功能回歸及 27 項工作負載原始輸出。使用 Python 3.10 以上版本，在原記錄路徑 `/workspace/rv32_000` 的新工作樹執行。保留 [E 的功能封存](../../docs/evidence/lsu-e-incoming-head-v1/README.md)與 AP5B 凍結清單供交叉核對。此步驟只讀取執行檔並計算雜湊。

```sh
e=experiments/soc-fetch-recovery-v1
d=docs/evidence/soc-fetch-recovery-v1
(cd "$d" && sha256sum --strict --quiet -c SHA256SUMS)
tar xzf "$d/functional.tar.gz"
PYTHONPATH=scripts python3 "$e/review.py" > build/review-fetch.json
cmp "$e/review.json" build/review-fetch.json
```

## 重新建置與量測

依[凍結清單](manifest.json)使用 Verilator 4.038、G++ 11.4.0、xPack RISC-V GCC 15.2.0、Spike 1.1.0 及 Python 3.10 以上版本。使用乾淨工作樹與新的輸出目錄。需要已凍結的 [AP5B 輸入](../../baselines/ap5b-post-lsu-v1/manifest.json)及 E 的功能封存。下列指令在專案根目錄執行。使用原始 RTL 提交重建時，另從本次驗證提交取出 review.py 及新增測試放在工作樹外執行。

```sh
e=experiments/soc-fetch-recovery-v1
b=build/$e
m="$e/manifest.json"
# 在新的建置目錄還原共用的 18 份定向測試 ELF
tar xzf docs/evidence/lsu-c-head-v1/functional.tar.gz --wildcards 'build/tests/*.elf'
# 依 AP5B 清單從已封存的工作負載還原 27 份輸入，不覆寫現有檔案
PYTHONPATH=scripts python3 - <<'RESTORE'
from pathlib import Path
from baseline_contract import load, sha
baseline = load()
archive = Path(baseline["measurement"]["formal_evidence"])
for row in baseline["workloads"]:
    source = archive / row["family"] / row["name"] / "input.elf"
    target = Path(row["source_elf"])
    if sha(source) != row["elf_sha256"]:
        raise ValueError(source)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    if sha(target) != row["elf_sha256"]:
        raise ValueError(target)
RESTORE
CPU_EXPERIMENT=soc-fetch-recovery-v1 python3 scripts/test_experiment_contract.py
python3 scripts/build_experiment_sim.py --experiment "$m" --out "$b/build-v1" --jobs 2
python3 scripts/qualify_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/qualification-v1"
python3 scripts/measure_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/measurement-10000ps-v1" --period-ps 10000 --jobs 2
PYTHONPATH=scripts python3 "$e/review.py"
```

[複核程式](review.py)先檢查建置與功能測試來源，再核對 27 份 ELF、模擬器執行命令、數值、週期、記憶體以及 E 版的對照資料。[本輪結果](review.json)逐項列出週期數。重建的執行時間、絕對路徑與提交識別碼可能不同，因此應比對功能與量測欄位。

這是固定 CPU 週期 10 ns、取指與資料記憶體服務各 10 ns 的功能與週期比較。沒有重新執行實體設計，E 的面積與時序結果僅適用於原 E 版。
