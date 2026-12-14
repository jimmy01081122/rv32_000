# S3 機器模式中斷與裸機 BSP

2026-12-14 UTC · RTL `0816368` · BSP 與測試 `db8ae4a` · [逐次 trap 記錄](results.txt) · [位址與重置值](../../../docs/S1_INTERFACES.md)

## 中斷邊界

單核心的[控制器](../../../rtl/soc/rv32_s3_irq.sv)使用同一個 100 MHz 模擬時脈。位址與來源分配為原型，沿用 [JSON](../../../rtl/soc/s1_map.json) 產生韌體與 RTL 常數。

| 來源 | 條件 | CPU 啟用 | mcause | 解除方式 |
| --- | --- | --- | --- | --- |
| 計時器 | 64 位元無號 mtime ≥ mtimecmp | mie[7] | `0x80000007` | 設定未來的比較值 |
| 按鍵 | FIFO 非空且 IRQ.ENABLE[0] | mie[11] | `0x8000000B` | 每筆 INPUT.ACK 移除一個事件 |
| 顯示 | 影格完成旗標且 IRQ.ENABLE[1] | mie[11] | `0x8000000B` | IRQ.CLEAR 寫 2，當拍新完成優先 |

- `IRQ.PENDING` 保留遮罩前狀態。兩個外部來源共用一條線，軟體讀 `PENDING & ENABLE` 並逐一處理。顯示完成是黏滯位元，可能合併多幀。讀 DISPLAY.FRAMES 追蹤數量，另查 DISPLAY.STATUS 判斷錯誤。
- [CSR](../../../rtl/csr/rv32_ooo_csr.sv) 的 mip[11,7] 反映兩條硬體電平，寫入無效。所有中斷另須 mstatus.MIE。兩者同時有效時外部優先。計時器每拍遞增，寫入 mtime 的當拍及重置除外。主機暫停取指時，計時與 DMA 仍繼續。
- [ROB](../../../rtl/rob/rv32_ooo_rob.sv) 在中斷被允許時停止配置。已派發指令依序退休，若有同步例外則先處理，分支重導仍生效。等待期間重新判斷電平與遮罩，來源消失即可恢復派發。直到 ROB 空且解碼端有有效指令，才將該指令 PC 存入 mepc，mtval 清零，重導至直接模式 mtvec。中斷本身不計入 minstret，trace 的 insn 為零。
- 硬體進入時把 MIE 存到 MPIE 並清除 MIE。處理程式保持關閉，MRET 恢復 MIE，仍有效的來源可立即再次進入。這項策略要求匯流排最後會回應且取指能繼續。暫停取指或記憶體長時間背壓都會延後中斷。

## 使用 BSP

[啟動碼](../../../software/soc/s3/start.S) 負責設置 SRAM 堆疊、清除 BSS、安裝 mtvec，使用 128 bytes 的整數保存區及原堆疊。應用程式提供 `main` 及 [bsp_trap](../../../software/soc/s3/bsp.h)。中斷回傳傳入的 PC，只有已識別且可跳過的同步例外才可調整返回 PC。[範例](probe.c)示範設定來源、計時器與臨界區。

- `bsp_time()` 採高、低、高讀取並檢查進位。`bsp_alarm()` 依序寫比較值低半全一、高半、最後的低半。臨界區用 `bsp_irq_save()` 及 `bsp_irq_restore(saved)` 保留原全域狀態。
- [連結腳本](../../../software/soc/s3/app.ld) 把程式置於 APP、BSS 置於 SRAM，留至少 16 KiB 堆疊。尚不載入有初值的可寫全域變數。以 RV32IM + Zicsr、ILP32 編譯。處理程式不得使用浮點或重開中斷，未提供浮點上下文、巢狀 ISR、WFI 或 RTOS 排程。
- S2 互動計數器仍使用輪詢。S3 韌體在完整 Verilator SoC 上運行，離線指令級模型未加入 CSR 或中斷。

## 回歸與量測

從專案根目錄執行。使用 Verilator 4.038、G++ 11.4、xPack RISC-V GCC 15.2、Python 3.10 及 GNU Make。可透過 RISCV_CC 指定編譯器。腳本輸出含 ELF、韌體映像和模擬模型，放在 build/soc/s3。

```sh
verification/soc/s3/unit.sh
verification/soc/s3/room.sh
verification/soc/s3/run.sh
sha256sum -c verification/soc/s3/SHA256SUMS
```

[單元測試](unit.cpp)掃過兩個 256-byte 區塊的 1,024 組位址與方向，另測 32 位進位、64 位回繞、比較相等、違規資料、未提交的寫入、清除競爭及重置。[系統測試](system.cpp)從同一份 Boot ROM 驗證 CRC32，主機依照握手注入三次按鍵。依序觀察以下情境。

1. 遮罩期間保留的按鍵與計時器同時有效。先進外部中斷，MRET 後再進計時器，兩次 mepc 都是 `0x80000168`，返回後核對暫存器運算。
2. 單獨遮罩計時器及兩層臨界區都須保留待處理事件。解除遮罩後各進入一次。
3. UART TX 提交時送入按鍵，僅收到一次 K。讀取唯寫 IRQ.CLEAR 時送入另一個按鍵，先取得 cause 5 和正確 mtval，跳過該指令後才接外部中斷。
4. 在累加迴圈中再次計時，返回後檢查總和 79,800。掃描版另以真實 DMA 完成第一張 76,800 像素的零值影格，檢查影格計數、無錯誤及清除次數。

| 韌體 | Cache | 完成拍數，含 ROM 預載 | trap 次數 | TX 同拍按鍵到 trap | 最後像素到 trap |
| --- | --- | ---: | ---: | ---: | ---: |
| probe | 關 | 322,845 | 8 | 7 拍 | 未啟動顯示 |
| probe | 開 | 314,468 | 8 | 8 拍 | 未啟動顯示 |
| scan | 開 | 3,659,040 | 9 | 8 拍 | 5 拍 |

三組皆為三次按鍵 ACK、四次計時器中斷、一次同步例外及一次 UART 輸出。延遲終點是主機看到 trap trace，未包含執行 ISR 的時間。這些為固定刺激的單次觀察，無最壞延遲保證。

[ROB 與 LSU 測試](room.sh)沿用 344 項既有案例。首次測試在 head-guard-misaligned 失敗，歷史比較要求錯位 store 取得退休 ACK。自 S1 裝置順序修正後，LSU 必須拒絕退休並回報例外。S3 腳本選用 LSU_PRECISE_STORE_FAULTS 檢查無 ACK、無結果、正確 tag、cause 6 與 mtval 0x2001，保留歷史比較的原預期。344 項通過，未重跑歷史全部變異測試。

另通過 [S1](../s1/README.md) 的靜態、單元與系統驗證，含 153,600 像素、[S2](../s2/README.md) 快取版 FENCE.I 測試、[取指](../cache_preflight/README.md) 48 項、[雙機](../text_pair/README.md) 四個情境及 [ROB 載入回應比較](../../../experiments/lsu-c-head-v1/check_head_load.py)。本輪未重新量測 27 項效能、實體時序或面積。
