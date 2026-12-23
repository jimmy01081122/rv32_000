# RISC-V 行動通訊 SoC 專案計畫

版本 3.15，2026-12-23 UTC

**目標是開發以自研 RISC-V 處理器運作的行動通訊裝置，並讓使用者從一個程式或作業系統操作，逐層追蹤到 SoC 元件內部的資料流。** 系統需整合 AXI4-Lite 匯流排、顯示、輸入、視訊、音訊與通訊周邊，並提供從啟動程式、驅動、RTOS、服務到應用程式的完整軟體堆疊。專案包含自研 RTOS，並以現有 RTOS 做整合參考。

從現有硬體與開源工具出發，沿用無固定時程、不進行 tape-out 的範圍。先以模擬驗證可操作性。對外連網、實體數據機、行動網路服務與實機原型的範圍另行決定。

## 可視化方向

主視圖以一次操作為起點。先看資料經過哪些軟體與硬體，再選取其中一筆交易，對照原始碼、指令、暫存器、匯流排訊號和元件狀態。3D 機身保留作為輸入與顯示的輔助視圖。

[首個可重播案例](sim/flow/README.md)從 Linux 主機的 Bash 管線追到兩台裸機 RV32 收發「你」。[顯示案例](sim/flow/pixels/README.md)可從 S2 機器碼追到像素，也可從畫面反查指令。下一個建議案例是把 S4 收件與字型繪製串接起來。待選定 OS 和執行環境後，再把目標機上的應用呼叫、排程、驅動和中斷接入同一條時間軸。實際執行 Bash 需要相容的使用者環境，RTOS 選型仍開放。

## 已確認的開發順序

先做裸機韌體和硬體介面，暫不選定 RTOS。第一版通訊先讓兩台獨立模擬裝置互傳文字，再擴充語音與視訊。未來參考 RTOS 與自研 RTOS 的實作次序另議。

[雙端裸機原型](verification/soc/text_pair/README.md)已在兩個 CPU 實例上完成固定文字問答。接收端使用讀取不會清除的測試暫存器。該實驗保留做歷史比較。

[原生指令埠修正](experiments/soc-fetch-recovery-v1/README.md)已處理重導後的舊回應及 FENCE.I 的 CSR 副作用，並維持 E 在原記憶體時序下的 27 項週期結果。[S1 裝置順序實驗](verification/soc/mmio_fifo/README.md)已重現 FIFO 資料遺失、漏讀與顛倒。已採用[裝置讀取獨立暫存](experiments/soc-mmio-order-v1/README.md)，裝置頁的讀寫都須經 ROB 隊首授權。普通 RAM 仍可投機讀取與轉送。

[單機 SoC 整合](verification/soc/s1/README.md)已接通 S1 的 TEST、UART、ROM、SRAM 及 AXI4 主機 RAM，S2 加入按鍵 FIFO 和唯讀顯示 DMA。[3D 機身與裸機計數器](sim/handset/README.md)可由鍵盤或機身按鍵操作，支援指令級功能模擬、定向 RTL 重播和單機逐週期連線。雙機收發已在同一個 SoC 頂層驗證，尚待整合 3D 聊天畫面。

[S3 裸機中斷](verification/soc/s3/README.md)已驗證 64 位元計時器、按鍵、影格完成、遮罩、例外優先及整數上下文返回。原型採單核心、直接模式、非巢狀處理。3D 計數器仍輪詢。

[S4 雙機文字](verification/soc/s4/README.md)使用兩台完整 SoC。RTL 處理收發 FIFO、背壓和中斷，裸機韌體處理封包、重送與去重。連線中斷保留工作階段，任一端重啟則開新階段。終端模式可收發 UTF-8，3D 端的文字輸入、韌體字型與狀態顯示待整合。

## 已確認的架構方向

- 採混合型記憶體架構。128 KiB 片上 SRAM 支援啟動與即時工作，8 MiB 外部 RAM 容納主要應用與多媒體資料。加入 Cache 與外部記憶體控制器。
- 確認採雙啟動模式。CPU 回歸保留直接載入 ELF，SoC 由 8 KiB Boot ROM 啟動並檢查韌體 CRC32。
- AXI4-Lite 用於周邊控制，AXI4 與 DMA 負責大量資料傳輸。[S1 位址與介面](docs/S1_INTERFACES.md)已確認。先採 32 位元 AXI4，I／D 各 8 KiB 二路的 Cache 已作為[可選配置](verification/soc/s2/README.md)接入，預設保留旁路。
- [首版顯示](docs/MOBILE_SOC.md#首版顯示規格)確定採直式 240 × 320、RGB565、雙緩衝與模擬時間 30 Hz。CPU 軟體繪圖，專用唯讀 DMA 掃描，主機負責 3D 機身。暫不加入 GPU。
- S3 中斷與 S4 通訊的暫存器配置採原型。通訊分工及重啟邊界已確定。影音資料路徑、外網與系統管理細節延後討論。

## 使用者如何驗收

選取一個 UTF-8 位元組，從應用程式追到發送端寫入、接收端讀取、釋放 FIFO 與確認整則訊息。畫面須能對回實測事件，區分主機時間與模擬週期、硬體握手與軟體確認。更改一筆資料或計數時，驗證工具應拒絕不一致的紀錄。

裝置互動方面，在 A 操作按鍵，A 的韌體讀取輸入、組成訊息並送出。B 的韌體收取訊息，更新畫面並回覆。中斷連線後兩端要能顯示狀態、重新連線，且不能重複顯示同一則訊息。後續讓同一對裝置交換語音和連續影像。每項驗收均須能以無圖形介面的測試重播。

現有單機計數器提供獨立驗收。按下一個虛擬按鍵，CPU 讀到一筆事件並把計數加一寫回畫面。暫停 CPU 後再按鍵，畫面上的計數必須等韌體恢復執行才會改變。這能直接檢驗 3D 介面是否真的接到 SoC。

## 開發順序與完成條件

階段編號供追蹤，S4 的裸機通訊驗證可與 S1 至 S3 並行。介面細節與量化目標由使用者共同決定。[系統架構、介面與驗收細節](docs/MOBILE_SOC.md)

| 階段 | 交付內容 | 完成條件 |
| --- | --- | --- |
| S0　現況盤點 | 保留 CPU E 的證據，檢查匯流排、記憶體與中斷缺口 | 已重現[錯誤路徑讀取](docs/evidence/soc-mmio-preflight/README.md)，S1 已在暫用裝置頁驗證修正 |
| S1　處理器接周邊 | 裝置存取順序、AXI4-Lite 橋接器、解碼、測試暫存器與序列主控台 | 韌體輸出開機字串，正確交易恰好一次，錯誤路徑零副作用，背壓與錯誤可重播 |
| S2　互動原型 | 顯示緩衝區、按鍵事件、裸機驅動、3D 機身與螢幕 | 按鍵計數測試、暫停控制與無畫面重播一致 |
| S3　中斷與 BSP | 機器模式計時器與外部中斷、裸機驅動、BSP | 以裸機測試驗證計時器、遮罩、巢狀事件處理策略、上下文保存與返回 |
| S4　雙端文字通訊 | 裸機收發介面、文字應用與可重播鏈路 | 雙向收發、斷線復原、佇列滿載和重送測試通過 |
| S5　影音 | 音訊輸入／輸出、視訊擷取／播放、資料搬移與同步 | 兩端交換音訊與連續影像，量測延遲、掉幀、緩衝耗盡與音畫偏差 |
| S6　RTOS 整合（選型待定） | 排程、同步、計時、IPC、移植層與系統整合 | 同一組驅動與應用測試在參考 RTOS 和自研 RTOS 上通過，列出資源與行為差異 |

## 變更與驗證流程

- 先寫使用情境、介面規格、失敗模式和驗收案例，再共同審查架構選項。S1 的優先議題是裝置位址分類與不可撤銷的讀寫時點。
- 每項改動分支隔離。軟硬體共用一份暫存器定義，變更時同步更新驅動、驗證模型與相容性說明。分別跑模組、匯流排、CPU 加韌體、系統及互動驗證。
- 里程碑保留來源 SHA、工具版本、ELF、執行命令、測試種子及結果雜湊。保留失敗案例與限制。驗收條件放寬、對外通訊或系統邊界變更需先討論。
- CPU 整數發射策略研究暫緩。AP5B、C、D、E 與固定 27 項工作負載繼續作 CPU 回歸參考。原有兩類效能各 ≥1.20×、標準元件面積 ≤1.10× 的目標只適用於原 CPU 比較範圍。影音緩衝區、周邊與整顆 SoC 的預算要另行評估。

## CPU 研究紀錄

以下保留轉向前的決策與測量。文中的候選順序及下一步均屬當時的 CPU 研究計畫。

版本 2.31，2026-12-12 UTC。以使用者選定的 C、100 MHz、固定 10 ns 記憶體為起點，已完成 E「成功回應當拍寫回與退休隊首 load」獨立實驗。相對原始 AP5B，Embench／FP32 為 **1.092029×／1.130845×**，標準元件面積 **0.991344×**。兩類效能仍需改善。共用實體流程出現 FF hold 違規，另加一顆 rst 緩衝器並重新全域繞線後通過 100 MHz 三角檢查。[E 的完整證據](docs/evidence/lsu-e-incoming-head-v1/README.md)

E 相對 C 有 26 項改善，CRC32 慢 3.431%。建議保留 E 為下一輪候選，先觀測整數 IQ 的 ready、發射順序與 MUL 相依鏈，再共同決定是否改動發射策略。[C 的回應資格](docs/evidence/lsu-c-response-eligibility/README.md) · [相依性診斷](docs/evidence/lsu-c-load-dependencies/README.md) · [C／D 實體比較](docs/evidence/lsu-c-head-v1/physical/README.md)

固定 10 ns 記憶體與 100 MHz CPU，C 的 Embench／FP32 為原基線的 1.079442×／1.111306×，D 為 1.080791×／1.111253×。兩版面積均達標，兩類效能仍低於各 1.20× 的目標。[C 功能成績](docs/evidence/lsu-c-head-v1/README.md) · [D 同頻與提頻成績](docs/evidence/lsu-d-head-store-v1/README.md)

2026-11-13 已核准先做 [LSU 仲裁](experiments/lsu-load-arb-v1/README.md)：
以 A+B 為父版本，先驗證首次 head-store marking 的有限 load 優先。
新 RTL 的功能／完整 27 項與獨立複核已完成：名義 100 MHz 下，Embench／FP32
為原基線的 1.070636×／1.101087×；相對 A+B 是 0.996920×／1.011798×。
PID 改善，但 FFT／statemate 退步。實體資格尚未量測，原基線不變；詳見[本輪審查](docs/LSU_ARBITRATION_REVIEW.md)。
[目前 critical paths](docs/CRITICAL_PATHS.md)列出已驗證父版本的時序。
[仲裁逐拍診斷](docs/LSU_ARBITRATION_DIAGNOSIS.md)已完成六組 observer 開／關、
5,504,081 拍及完整退休順序核對。使用者於 2026-11-16 核准
[ROB 至少兩格可用時才讓行](experiments/lsu-rob-room-v1/README.md)；父／候選各 344
pin 案例、六個 RTL 負向控制、全核心及完整 27 項均通過。相對 A+B 的兩類分數為
1.002181×／1.019078×；statemate 殘留退步 0.526%，完整取捨見[審查](docs/LSU_ROB_ROOM_REVIEW.md)。
ROOM 後續通過三角 9.8 ns，標準元件面積為 21,498.75 µm²。[ROOM 實體結果](docs/LSU_ROB_ROOM_PHYSICAL.md)

### CPU 研究階段的決策

- 以現有主機與開源軟體進行 CPU 架構、驗證及 ASIC PPA 研究。
- 不進行 tape-out；目前沒有另購主機、FPGA 或商用 EDA 的計畫。
- 時程沒有硬性限制，依驗證與量測證據推進。
- 一般嵌入式效能與單精度浮點效能同等重要，兩者都必須有改善目標。
- 一般嵌入式主集合採完整 Embench-IoT 1.0 的 19 項，保留原始數值精度及軟體浮點／函式庫成本。
- FP32 集合採 4 項控制／DSP、4 項矩陣／ML，兩個子群各占 50%；既有數值資格確認通過，v1 fixture／容差／ELF 已固定。
- FP32 主編譯設定採 `-ffp-contract=fast -fno-fast-math`，off 留作敏感度對照。
- LSU 列為第一優先候選方向；[六案例／三延遲研究與 A／B／C 方案](docs/LSU_OPTIMIZATION_REVIEW.md)已可審查。
  已核准先做 A（回應交接重疊），B（head-store marking）另作獨立對照；[ready／store-error 介面修復](docs/LSU_INTERFACE_FIX.md)已完成定向與全集合功能回歸，[新基線](docs/evidence/2026-10-18/post-lsu-baseline/README.md)已完成正式 27 項與 global-route 量測。
- 使用者參與優化方向、架構取捨、策略調整與工作流程決策。
- 使用者已選架構圖 1、3、5，先做[獨立 A 同流程準備、FP 阻塞觀測與 FPU 關鍵路徑研究](docs/OPTIMIZATION_135_STUDY.md)。觀測有界定數據範圍及正／負控制；2026-11-08 已核准[獨立 A+B 實驗](experiments/lsu-ab-v1/README.md)，整數除法器先做診斷；後續架構取捨仍共同選擇。
- 修正後基線採固定記憶體實際時間；ASAP7 RVT、TT 建置與獨立 SS／FF 時序檢查，
  先固定 global-route 寄生估算層級。正式 27 項通過；週期 10 ns、面積 22,081.1184 µm²，
  I response／I initiation interval／D response 各固定 10 ns。
- 先整理文件，再資格確認工作負載及 AP5B 基線，之後選擇 CPU 優化方案。

目前 ASIC 研究沿用既有 OpenROAD/ASAP7 資產。ASAP7 是預測製程，結果代表
指定工具與模型下的研究量測。舊版 Nangate45/SKY130HD 雙平台計畫與 1 GHz
目標已退出現行計畫；不要求重建那些環境。

### CPU 文件與實作

目前實作為 scalar OoO、單寬退休的 RV32IMF + Zicsr 目標核心，包含 AP5B
LSU response buffer；修正後完整工作負載功能回歸及固定時間準備量測已通過，正式 global-route／執行時間研究基線已完成；完整 ISA 驗證仍有獨立缺口。

- [architecture_spec.md](architecture_spec.md)：現行實作與需維持的架構要求。
- [uop_spec.md](uop_spec.md)：現行封包與來源程式碼對照。
- [docs/STATUS.md](docs/STATUS.md)：證據範圍、已知落差與未完成事項。
- [docs/WORKLOADS.md](docs/WORKLOADS.md)：候選集合、量測條件與已核准的規劃目標。
- [docs/FP32_BALANCED_PROPOSAL.md](docs/FP32_BALANCED_PROPOSAL.md)：已選 FP32 均衡集合、來源及評分權重。

G0 的長篇契約保留於 [歷史文件](docs/archive/README.md)，供追溯設計意圖與
舊章節引用。它們不再代表目前已實作或已驗證的功能。

### CPU 研究的原始目標

| 項目 | 規劃目標 | 已凍結的 v1 比較條件 |
| --- | --- | --- |
| 一般嵌入式吞吐 | 相對 AP5B 基線的加速比幾何平均 ≥ 1.20 | 完整 Embench19、ELF 與正式 10 ns 基線已固定 |
| FP32 吞吐 | 獨立集合的加速比幾何平均 ≥ 1.20 | 均衡八項、數值、權重與正式 10 ns 基線已固定 |
| 標準元件面積 | ≤ 基線的 1.10 倍 | 同一實體流程及量測邊界 |

三項數字已獲使用者核准作規劃目標（2026-10-17），兩類效能獨立報告且均須達標。
這不是已量得的改善；正式驗收使用已凍結的 AP5B v1 基線、完整工作負載及量測契約。
個別工作負載退步超過 5% 須共同審查仍是提案，尚未核准為驗收規則。
既有腳本中的 CoreMark/MHz ≥ 2.50 是舊流程門檻；本次文件整理沒有改動它。
絕對 MHz、耗能目標與功耗上限仍待共同討論；10 ns 是已量得的研究基線。

### CPU 研究里程碑

| 工作 | 目前狀態與完成證據 |
| --- | --- |
| 文件／環境整理 | 現行入口與實作對照完成；暫移的工具映像、歷史暫存及 checkout 已還原並核對 |
| 工作負載與目標 | Embench19／FP32 均衡八項已資格確認，數值／ELF／權重與兩類各 1.20× 目標已凍結 |
| 修正後 AP5B 基線 | 完整 27 項、固定記憶體時間及 global-route 研究基線已完成；原基線保持不變 |
| A／B 獨立對照 | [A 同流程資格](docs/evidence/2026-11-05/optimization-135-A/README.md)與[B 完整驗證](docs/LSU_B_COMPLETE_VALIDATION.md)完成；兩類效能目標未達 |
| 架構圖 1／3／5 | [既有 profile、FP 發射觀測、native 路徑與 A 同流程研究](docs/OPTIMIZATION_135_STUDY.md)完成 |
| A+B 與 DIV 診斷 | [A+B 功能／實體／兩個完整操作點](docs/LSU_AB_REVIEW.md)及獨立唯讀整數 DIV／REM 診斷完成；PID 的仲裁互動已由波形定位 |
| 完整驗證與實體後續 | ACT4、完整 trap／CSR／IEEE-754 覆蓋、詳細繞線與切換活動功耗仍有獨立缺口，見[現況](docs/STATUS.md) |
| ROOM 實驗 | ROB 空間限制完成功能／全 27 項；兩類分數皆優於 A+B 及仲裁 v1，保留個別退步；最短已測合格 9.8 ns，面積 0.973626× 原基線 |
| C／D 同流程比較 | C 為 9.8 ns、21,442.72 µm²，D 為 9.9 ns、21,528.84 µm²。[交叉路徑與面積](docs/evidence/lsu-c-head-v1/physical/README.md) |
| E 的成功回應當拍退休 | [完整驗證與三角時序](docs/evidence/lsu-e-incoming-head-v1/README.md)完成，保留原始違規與修正後資料庫 |

#### A+B 歷史結果

A+B 在 100 MHz 的 Embench／FP32 分數為 **1.073943×／1.088248×**；
同流程標準元件面積 **21,663.036900 µm²**，原基線比 **0.981066×**。
最短已測合格 9.4 ns，相鄰 9.3 ns SS 實測失敗；100 MHz 與 9.4 ns 兩點各完成
27 項及 3,629 數值／per-PC 工作量審查。固定 10 ns 記憶體在提頻點需跨兩拍，
建議以 **100 MHz** 作下一輪比較。這是已測兩點的選擇，不宣稱搜尋過所有操作點。

A+B 相對 A 的 27 項中 22 項較快、五項較慢；PID 執行時間增加 14.00%。
完整 ROI 波形確認 store 優先改變下一迴圈 load 的請求順序，510 個穩定迴圈間隔
從 A 的 14 cycles 變成 A+B 的 16 cycles。新的實體關鍵路徑在 INT EX0／LSU 輸出，
FPU 路徑緊接其後；不能直接沿用 B 的時序排序。

#### A+B／ROOM 階段曾評估的方向

1. **ROB 空間限制的操作點**：以完整 27 項與固定記憶體服務評估兩個工作點，建議採用 100 MHz 作下一輪比較。[完整實體結果](docs/LSU_ROB_ROOM_PHYSICAL.md)。
2. **C 的 registered-load 前瞻**：以 A+B 的 GEMM／Cholesky 剩餘交接等待作 FP32 候選；等待比例不是可省週期。
3. **整數 DIV／REM**：以已完成的唯讀診斷選擇低成本提前結果或每拍兩個商位元；B 的運算元分布不能改標為 A+B。

詳見[完整比較及限制](docs/LSU_AB_REVIEW.md)與[目前架構圖](docs/ARCHITECTURE_MAP.md)。
LSU 仲裁第一版已完成功能驗證與量測，退步逐拍診斷亦完成；ROB 空間限制已獲選擇，
序號距離仍是未選備案。既有軌跡的條件涵蓋率不是修改後的效能預測。
C 與後續的 D 均已完成實驗。整數 DIV／REM 仍是待選方向。
記憶體 outstanding、工作負載、評分及基線契約維持不變。
