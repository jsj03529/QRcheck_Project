/*
 * [checkin.js] 출석 페이지의 버튼 동작 (휴대폰 브라우저에서 실행됨)
 *
 * 하는 일
 *   1. 출석하기 버튼을 누르면 이름(+학번)을 서버 /api/checkin 으로 보낸다
 *   2. 서버 답(status)에 따라 화면을 바꾼다
 *        ok / already     → 난수 번호표 보여주기
 *        need_student_id  → 점선 '학번' 칸 보여주기 (DB에 같은 이름이 있음)
 *        그 밖            → 빨간 안내 문구
 *
 * 페이지를 새로 고치지 않고 fetch로 서버와 주고받아서, 입력한 이름이 그대로 남아 있다.
 */
(() => {
  // 자주 쓰는 화면 요소들을 미리 찾아 둔다 (id는 checkin.html 참고)
  const $ = (id) => document.getElementById(id);
  const form = $("checkin-form");
  const nameInput = $("name");
  const studentIdInput = $("student-id");
  const dup = $("dup");             // 점선 '학번' 상자
  const dupNote = $("dup-note");
  const error = $("error");         // 빨간 안내 문구 자리
  const button = $("submit");       // 출석하기 버튼
  const requireStudentId = form.dataset.requireStudentId === "true";
  const NAME_KEY = "qr-attendance-name";

  // 지난번에 출석한 이름을 휴대폰에 기억해 두었다가 자동으로 채워 준다 (다음 주엔 버튼만 누르면 됨)
  // try/catch: 사생활 보호 모드 등에서 localStorage가 막혀 있어도 페이지가 멈추지 않게
  try {
    const saved = localStorage.getItem(NAME_KEY);
    if (saved) nameInput.value = saved;
  } catch (e) {}

  function clearError() {
    error.textContent = "";
    nameInput.removeAttribute("aria-invalid");
    studentIdInput.removeAttribute("aria-invalid");
  }

  // 안내 문구를 띄우고, 어느 칸이 문제인지 빨간 테두리 + 커서 이동
  function showError(message, input) {
    error.textContent = message;
    if (input) {
      input.setAttribute("aria-invalid", "true");
      input.focus();
    }
  }

  // 이름을 바꾸면 학번 칸은 다시 숨긴다 (다른 이름이면 학번이 필요 없을 수 있으니)
  nameInput.addEventListener("input", () => {
    clearError();
    if (!requireStudentId && !dup.hidden) {
      dup.hidden = true;
      studentIdInput.value = "";
    }
  });
  // 학번 칸에는 숫자만
  studentIdInput.addEventListener("input", () => {
    studentIdInput.value = studentIdInput.value.replace(/\D/g, "");
    clearError();
  });

  // 출석 성공: 입력 폼을 숨기고 난수 번호표를 보여준다
  function showTicket(data) {
    $("ticket-status").textContent = data.status === "already" ? "이미 출석했어요" : "출석 완료";
    $("ticket-code").textContent = data.code || "----";
    $("ticket-name").textContent = `${data.name} 님`;
    form.hidden = true;
    const ticket = $("ticket");
    ticket.hidden = false;
    ticket.classList.add("is-shown");   // 번호표가 아래에서 살짝 올라오는 애니메이션
    try {
      localStorage.setItem(NAME_KEY, data.name);
    } catch (e) {}
  }

  // 출석하기 버튼을 눌렀을 때
  form.addEventListener("submit", async (event) => {
    event.preventDefault();   // 폼 기본 동작(페이지 새로 고침)을 막고 fetch로 직접 보낸다
    clearError();

    // 서버에 보내기 전에 휴대폰에서 먼저 간단히 확인
    const name = nameInput.value.trim();
    if (!name) return showError("이름을 입력해 주세요.", nameInput);

    const needsStudentId = !dup.hidden;   // 학번 칸이 보이는 상태면 학번도 같이 보낸다
    const studentId = studentIdInput.value.trim();
    if (needsStudentId && !/^\d+$/.test(studentId)) {
      return showError("학번을 숫자로 입력해 주세요.", studentIdInput);
    }

    button.disabled = true;           // 두 번 눌리지 않게 잠깐 버튼 잠금
    button.textContent = "출석 확인 중";
    try {
      // 서버로 데이터 전송 → main.py의 checkin_api() → service.py의 check_in()
      const res = await fetch("/api/checkin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: form.dataset.token, name, student_id: needsStudentId ? studentId : null }),
      });
      const data = await res.json();

      if (data.status === "ok" || data.status === "already") {
        showTicket(data);
      } else if (data.status === "need_student_id") {
        // 같은 이름이 있음 → 점선 학번 칸을 보여주고, 학번을 넣은 뒤 다시 출석하기를 누르게 한다
        dup.hidden = false;
        dupNote.textContent = data.message;
        studentIdInput.focus();
      } else if (data.status === "wrong_student_id") {
        showError(data.message, studentIdInput);
      } else if (data.status === "not_found") {
        showError(data.message, nameInput);
      } else {
        // 지난 활동일 QR, 출석 시간 아님, 다른 휴대폰으로 이미 출석 등
        showError(data.message || "출석하지 못했어요. 다시 눌러 주세요.");
      }
    } catch (e) {
      showError("서버에 연결하지 못했어요. 와이파이를 확인하고 다시 눌러 주세요.");
    } finally {
      button.disabled = false;
      button.textContent = "출석하기";
    }
  });
})();
