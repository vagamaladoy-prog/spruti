const API_BASE =
  typeof window !== "undefined" && window.SPRUT_API_BASE
    ? window.SPRUT_API_BASE
    : "http://127.0.0.1:8000";

function detailToRu(detail) {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (!item || typeof item !== "object") {
          return String(item);
        }
        const loc = Array.isArray(item.loc) ? item.loc.join(".") : "";
        const msg = item.msg || "ошибка поля";
        return loc ? `${loc}: ${msg}` : msg;
      })
      .join("; ");
  }
  return "Ошибка запроса";
}
const map = L.map("map", { zoomControl: true }).setView([41.2995, 69.2401], 12);
const taskById = new Map();
const taskMarkers = [];
let selectedTaskId = null;

L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
  subdomains: "abcd",
  maxZoom: 20
}).addTo(map);

const tabLogin = document.getElementById("tabLogin");
const tabRegister = document.getElementById("tabRegister");
const loginForm = document.getElementById("loginForm");
const registerForm = document.getElementById("registerForm");
const loginEmail = document.getElementById("loginEmail");
const loginPassword = document.getElementById("loginPassword");
const regName = document.getElementById("regName");
const regEmail = document.getElementById("regEmail");
const regPassword = document.getElementById("regPassword");
const authStatus = document.getElementById("authStatus");
const uploadModal = document.getElementById("uploadModal");
const taskInfo = document.getElementById("taskInfo");
const uploadForm = document.getElementById("uploadForm");
const photoInput = document.getElementById("photoInput");
const cancelBtn = document.getElementById("cancelBtn");
const modalStatus = document.getElementById("modalStatus");

function setAuthStatus(text, type = "") {
  authStatus.textContent = text;
  authStatus.className = type ? `auth-status ${type}` : "auth-status";
}

function showLoginTab() {
  tabLogin.classList.add("active");
  tabRegister.classList.remove("active");
  tabLogin.setAttribute("aria-selected", "true");
  tabRegister.setAttribute("aria-selected", "false");
  loginForm.classList.remove("auth-form-hidden");
  registerForm.classList.add("auth-form-hidden");
}

function showRegisterTab() {
  tabRegister.classList.add("active");
  tabLogin.classList.remove("active");
  tabRegister.setAttribute("aria-selected", "true");
  tabLogin.setAttribute("aria-selected", "false");
  registerForm.classList.remove("auth-form-hidden");
  loginForm.classList.add("auth-form-hidden");
}

tabLogin.addEventListener("click", () => {
  setAuthStatus("", "");
  showLoginTab();
});

tabRegister.addEventListener("click", () => {
  setAuthStatus("", "");
  showRegisterTab();
});

function tentacleIcon() {
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="42" height="42" viewBox="0 0 42 42" fill="none">
      <defs>
        <filter id="g" x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="2.1" result="b"/>
          <feMerge>
            <feMergeNode in="b"/>
            <feMergeNode in="SourceGraphic"/>
          </feMerge>
        </filter>
      </defs>
      <g filter="url(#g)">
        <path d="M21 6c5.2 0 9.7 4.3 9.7 9.7 0 4.9-2.9 8.7-5.3 11.3-1.1 1.2-2 2.4-2.7 3.7-.6 1-1.6 1.6-2.8 1.6s-2.2-.6-2.8-1.6c-.7-1.3-1.6-2.5-2.7-3.7-2.4-2.6-5.3-6.4-5.3-11.3C9.3 10.3 13.8 6 19 6h2z" fill="#39FF14"/>
        <circle cx="17" cy="17" r="1.8" fill="#071106"/>
        <circle cx="25" cy="17" r="1.8" fill="#071106"/>
        <path d="M14.5 24.5c1.3 1.1 3.1 1.9 5.5 1.9 2.4 0 4.2-.8 5.5-1.9" stroke="#071106" stroke-width="1.6" stroke-linecap="round"/>
        <path d="M11 30c2-1.6 3.7-1.4 5.3.4M16 33c2-1.6 3.7-1.4 5.3.4M21 35.4c2-1.6 3.7-1.4 5.3.4M26 33c2-1.6 3.7-1.4 5.3.4" stroke="#39FF14" stroke-width="2.2" stroke-linecap="round"/>
      </g>
    </svg>
  `;
  const url = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
  return L.icon({
    iconUrl: url,
    iconSize: [42, 42],
    iconAnchor: [21, 34],
    popupAnchor: [0, -26]
  });
}

function openModal(task) {
  selectedTaskId = task.id;
  taskInfo.textContent = `${task.title} • ${task.reward_sp} SP`;
  modalStatus.textContent = "";
  modalStatus.className = "status";
  photoInput.value = "";
  uploadModal.classList.add("open");
  uploadModal.setAttribute("aria-hidden", "false");
}

function closeModal() {
  selectedTaskId = null;
  uploadModal.classList.remove("open");
  uploadModal.setAttribute("aria-hidden", "true");
}

function clearMarkers() {
  taskMarkers.forEach((marker) => marker.remove());
  taskMarkers.length = 0;
  taskById.clear();
}

async function loadTasks() {
  try {
    const res = await fetch(`${API_BASE}/tasks`);
    const tasks = await res.json();
    if (!res.ok || !Array.isArray(tasks)) {
      return;
    }
    clearMarkers();
    tasks.forEach((task) => {
      if (typeof task.lat !== "number" || typeof task.lon !== "number") {
        return;
      }
      taskById.set(task.id, task);
      const marker = L.marker([task.lat, task.lon], { icon: tentacleIcon() }).addTo(map);
      marker.bindPopup(
        `<strong>${task.title}</strong><br>${task.reward_sp} SP<br><button class="btn popup-btn" data-task-id="${task.id}" type="button">Загрузить фото</button>`
      );
      taskMarkers.push(marker);
    });
    if (tasks.length > 0 && typeof tasks[0].lat === "number" && typeof tasks[0].lon === "number") {
      map.setView([tasks[0].lat, tasks[0].lon], 13);
    }
  } catch {}
}

map.on("popupopen", (event) => {
  const popupEl = event.popup.getElement();
  if (!popupEl) {
    return;
  }
  const btn = popupEl.querySelector(".popup-btn");
  if (!btn) {
    return;
  }
  btn.addEventListener("click", () => {
    const id = Number(btn.getAttribute("data-task-id"));
    const task = taskById.get(id);
    if (task) {
      openModal(task);
    }
  });
});

cancelBtn.addEventListener("click", closeModal);
uploadModal.addEventListener("click", (event) => {
  if (event.target === uploadModal) {
    closeModal();
  }
});

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = loginEmail.value.trim();
  const password = loginPassword.value;
  if (!email || !password) {
    setAuthStatus("Введите email и пароль", "err");
    return;
  }
  const payload = new URLSearchParams();
  payload.append("username", email);
  payload.append("password", password);
  try {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: payload.toString()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.access_token) {
      setAuthStatus(detailToRu(data.detail) || "Ошибка авторизации", "err");
      return;
    }
    localStorage.setItem("sprut_jwt", data.access_token);
    setAuthStatus("Вход выполнен", "ok");
  } catch {
    setAuthStatus("Сервер недоступен", "err");
  }
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = regName.value.trim();
  const email = regEmail.value.trim();
  const password = regPassword.value;
  if (!name || !email || !password) {
    setAuthStatus("Заполните имя, email и пароль", "err");
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setAuthStatus(detailToRu(data.detail) || "Не удалось зарегистрироваться", "err");
      return;
    }
    setAuthStatus("Регистрация успешна. Войдите с теми же данными.", "ok");
    loginEmail.value = email;
    loginPassword.value = password;
    showLoginTab();
  } catch {
    setAuthStatus("Сервер недоступен", "err");
  }
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  modalStatus.textContent = "";
  modalStatus.className = "status";
  const token = (localStorage.getItem("sprut_jwt") || "").trim();
  if (!token) {
    modalStatus.className = "status err";
    modalStatus.textContent = "Сначала выполните вход";
    return;
  }
  if (!selectedTaskId) {
    modalStatus.className = "status err";
    modalStatus.textContent = "Задание не выбрано";
    return;
  }
  if (!photoInput.files || !photoInput.files[0]) {
    modalStatus.className = "status err";
    modalStatus.textContent = "Выберите фото";
    return;
  }
  const formData = new FormData();
  formData.append("task_id", String(selectedTaskId));
  formData.append("photo", photoInput.files[0]);
  try {
    const res = await fetch(`${API_BASE}/submissions`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: formData
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      modalStatus.className = "status err";
      modalStatus.textContent = detailToRu(data.detail) || "Не удалось отправить отчёт";
      return;
    }
    modalStatus.className = "status ok";
    modalStatus.textContent = "Отчёт отправлен";
    setTimeout(() => closeModal(), 900);
  } catch {
    modalStatus.className = "status err";
    modalStatus.textContent = "Сервер недоступен";
  }
});

loadTasks();
