# Báo cáo cá nhân · Day26 Release gate — PhamNguyenVu-2A202603436

## 1. Thông tin

- Họ tên: Phạm Nguyễn Vũ
- MSSV (trùng `student.yaml`): `2A202603436`
- Repository: https://github.com/phamvu65/K5-Track2-DAY26-PhamNguyenVu-2A202603436-LLMOps-AgentOps-Release-Observability
- Dataset version: `ds-33c47b101e`
- Hệ điều hành / Python: Windows / Python 3.14

## 2. CP1 — Trace agent ADK

- Trace Example 1 (span tool `say_hello`): `729f5d24a8a7b8b0ded097b50d628a6c`
- Trace Example 2 (`hello-agent-request`, tag `google-adk`, `cookbook`, metadata `example=named-trace`): `3ff2450dd2021e5c54888fb746f8c966`
- Trace Example 3 (`research-pipeline`, span riêng researcher/writer): `a90760daded6c56d99296051e8b70f28`
- Trace Example 4 (`adk-request`, score `user-feedback=1`): `f40ca77e50dcd5042dd738b2455371bd`
- Ảnh minh họa: `submission/evidence/cp1-trace-example1.jpg`, `cp1-trace-named.jpg`, `cp1-trace-pipeline.jpg`, `cp1-trace-score.jpg`.
- Vì sao Example 2 phải dùng `run_async()`: vòng lặp bất đồng bộ giữ OpenTelemetry context trong suốt `propagate_attributes(...)`; `run()` không duy trì đúng context ở luồng async nên tên/tag/metadata có thể không gắn vào span/trace của Agent.

## 3. CP2 — Release unit và baseline

- Digest v1: `sha256:417e8368e80dc27a`.
- Trường trong digest: `model`, `params`, `prompt`, `tools`. Trường mô tả như `name`, `description`, `commit_message` không nằm trong digest vì chỉ mô tả hoặc ghi chú, không thay hành vi chạy.
- Metric baseline v1: score `0.7000`; category `0.95`; priority `0.55`; escalate `0.60`; json valid `1.00`; tool error `0.00`; p95 `1073.5 ms`; cost `0.000064 USD/item`; n=`20`.
- Field yếu nhất: `priority_acc` đạt `55%`, thấp hơn đáng kể so với `category_acc=95%` và `escalate_acc=60%`. Hai trace minh họa: `c836de1b98082b86b9110f1853173211` (T005) và `cb3e6bca453c5dacb1f77509c903ddea`.
- Khi sửa `v1.yaml` sau khi đã đăng ký: `eval --label production` phát hiện digest file khác digest trong registry và dừng lại. Version registry là bất biến; sửa version cũ làm mất tương ứng bundle/digest đã phát hành, nên phải tạo bundle mới thay vì sửa.

## 4. CP3 — Eval gate

- INCONCLUSIVE: `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/exploratory-v1-limit10.json`; candidate chỉ n=`10`, policy yêu cầu n>=`15`, nên kết quả INCONCLUSIVE và reason `candidate.n: 10 < 15`.
- Thử bundle temperature: report `submission/reports/cp3-temperature.json`, gate `submission/reports/cp3-temperature-gate.json`; quyết định FAIL do `score_drop=0.216667 > 0.02`. Các check json valid, tool error, latency và cost đều đạt.
- INCONCLUSIVE nghĩa là thiếu bằng chứng, không chứng minh candidate pass hay fail; FAIL nghĩa là bằng chứng đủ và ít nhất một check vi phạm. Vì vậy INCONCLUSIVE không được coi là PASS.
- `score_drop` so với baseline (`baseline.score - candidate.score`) vì gate cần phát hiện regression tương đối của chính release đang chạy, thay vì chỉ kiểm tra candidate có vượt một điểm tuyệt đối không.

## 5. CP4 — Candidate và phát hành

- `v2` bổ sung quy tắc P1/P2/P3 và escalate trong prompt, nhắm trực tiếp vào điểm yếu priority/escalate của v1; giữ `model=logix-mini`, nhiệt độ `0.2`.

| Metric | v1 | v2 |
|---|---:|---:|
| score | 0.7000 | 0.966667 |
| category | 0.95 | 1.00 |
| priority | 0.55 | 0.90 |
| escalate | 0.60 | 1.00 |
| p95 latency | 1073.5 ms | 1112.7 ms |
| cost/item | 0.000064 USD | 0.000079 USD |

- Đánh đổi: latency tăng `39.2 ms` (ratio `1.0365`) và cost tăng `0.000015 USD/item` (ratio `1.2344`), đều trong ngưỡng policy (`1.3` và `2.0`) đổi lại score tăng `38.1% tương đối`.
- Paused: release `rel-f981560254`, judge coverage `0.65`, gate INCONCLUSIVE do thiếu đủ judge.
- Promoted: release `rel-f565fc2153`, gate PASS, candidate v2 được gắn production.
- Evidence: `submission/reports/rel-f981560254-gate.json`, `submission/reports/rel-f565fc2153-gate.json`, `submission/evidence/cp4-promoted.txt`, `cp4-actions-green.jpg`.
- Link PR: https://github.com/phamvu65/K5-Track2-DAY26-PhamNguyenVu-2A202603436-LLMOps-AgentOps-Release-Observability/pull/1
- Trace v1/v2: trace v1 `cb3e6bca453c5dacb1f77509c903ddea`; trace v2 có file candidate trong `submission/reports/rel-f565fc2153-candidate.json` và ảnh `submission/evidence/cp4-v2-production.txt`.

## 6. CP5 — Báo cáo sự cố hotfix

- Timeline: v3 được tạo và block lúc `rel-94c45f57e4` (`13:59:22Z`), override promoted lúc `rel-93f40b2de9` (`13:59:29Z`), quan sát production rồi rollback lúc `rel-e3801dc002` (`13:59:39Z`).
- Diff hotfix: chỉ đổi pinned field `params.temperature` từ `0.2` lên `1.3`; digest v2 `e917a31982a1d44d`, digest v3 `9e6dfa3399101c77`.
- Nguyên nhân gốc: tăng temperature làm `priority_acc` giảm `0.90 -> 0.65`, `escalate_acc` giảm `1.00 -> 0.60`, score giảm `0.966667 -> 0.683333` (drop `0.283334`). Gate FAIL check `score_drop > 0.02`; json/tool/latency/cost đạt. Trace minh họa v3: `e35a3faf3a3991563d51a42322b4bbe2` và `fdd7d85a31ba65b1af54d94d9350c386`.
- Nếu policy chỉ dùng ngưỡng tuyệt đối: v3 vẫn có score `0.6833` và các field có thể bị phát hiện bằng category/priority/escalate; nhưng nếu kiểm tra tuyệt đối chỉ score mà không so baseline, một candidate có thể tụt mạnh mà vẫn “trên ngưỡng” và không bắt được regression. Số liệu của dự án cho thấy drop so baseline là `28.33 điểm phần trăm`.
- Override: reason “Dien tap yeu cau Sales phat hanh khan; chap nhan regression co giam sat va rollback ngay”; ticket `INC-20261212-01`. Override phải giới hạn danh sách tên được phép, yêu cầu reason/ticket, ghi audit và có điều kiện giám sát/rollback.
- Rollback: `python src/run.py rollback --to-version 2 --reason "Regression temperature 1.3; khoi phuc bundle v2 da PASS gate" --ticket INC-20261212-01`; hoàn tất sau khoảng `10 giây` trong chuỗi thao tác. Bundle chỉ đổi pointer `production` từ v3 về v2, không cần deploy lại code hay tái eval.
- Phòng ngừa: giữ temperature thấp cho ticket classifier; cảnh báo khi pinned field thay đổi, bắt buộc CI gate và ít nhất hai ticket/trace đại diện cho priority/escalate trước khi promote.
- PR: https://github.com/phamvu65/K5-Track2-DAY26-PhamNguyenVu-2A202603436-LLMOps-AgentOps-Release-Observability/pull/2
- PR đỏ: `submission/evidence/cp5-actions-red.jpg`; block: `submission/evidence/cp5-blocked.txt`.

## 7. Bonus

- B1 — Canary: router giữ assignment theo `session_id`; test kiểm tra session giữ cohort khi ramp/abort, session canary drain, session mới stable sau abort và session đóng có thể gán lại. Hash ổn định theo session_id chưa đủ nếu router không lưu cohort: khi tăng phần trăm, mỗi lượt có thể bốc thăm và đổi bundle giữa chừng.
- B2 — Drift: PSI `0.5663`, mức `drift`. Phân phối giao trễ của tập cá nhân `25%` so với peak `57.5%`; hang hỏng `20% -> 5%`; sai địa chỉ `30% -> 17.5%`; hoàn tiền `15% -> 10%`; các khác giữ `10%`. Production v2 trên peak vẫn đạt score `0.933333`, json valid `0.95`, priority `0.95`, escalate `0.95`, p95 `1122.7 ms`, cost `0.000079 USD/item`. Đề xuất cảnh báo: stable <`0.1`, watch `0.1-0.2`, drift >`0.2`; đồng thời cảnh báo riêng nếu metric production giảm >ngưỡng gate.

## 8. Khó khăn và cách xử lý

- Môi trường Python mới chưa cài PyYAML/pytest; đã cài `requirements.txt` bằng `python -m pip install -r requirements.txt`.
- Thư mục tạm mặc định của Windows bị từ chối quyền truy cập khi pytest tạo fixture; đã chạy `python -m pytest -q --basetemp=.pytest-tmp`, kết quả `79 passed`.
- Không commit API key hoặc `.env`.

## 9. Tự đánh giá

- C1: đã hoàn thiện TODO 2–7 và lưu trace/ảnh minh họa.
- C2–C5: code lab, registry, audit và report đã có bằng chứng chạy lại.
- C6: repository, mã MSSV, báo cáo, evidence và file không được sửa đã được kiểm tra; link GitHub/PR cần xác nhận sau khi push.
- Học được quan trọng nhất: release phải là một unit bất biến có digest, gate phải phân biệt thiếu bằng chứng khỏi regression, và rollback nhanh nhất là dời label chứ không triển khai lại code.

## 10. Tài liệu tham khảo

- `CHECKPOINTS.md`, `RUBRIC.md`, `RULES.md`, `README.md`
- Google ADK + Langfuse/OpenTelemetry instrumentation trong source code
- Công cụ AI: GitHub Copilot/Copilot SDK trong VS Code, dùng để đọc source, sửa TODO, chạy test và tổng hợp bằng chứng.
