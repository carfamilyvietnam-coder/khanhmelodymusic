import './style.css'
import './song-share.css'

const isLocalAdminHost = ['localhost', '127.0.0.1'].includes(window.location.hostname)
const API_BASE = isLocalAdminHost
  ? 'http://127.0.0.1:8882/api'
  : (import.meta.env.VITE_API_BASE_URL || 'https://api.khanhmelodymussic.com/api')
const STREAM_PUBLIC_URL = (import.meta.env.VITE_STREAM_PUBLIC_URL || 'https://pub-914b2d328ae64b248b1057dc9e8aad33.r2.dev').replace(/\/+$/, '')
const STREAM_CATALOG_URL = STREAM_PUBLIC_URL ? `${STREAM_PUBLIC_URL}/catalog/songs.json` : ''
const PUBLIC_SITE_URL = 'https://khanhmelodymussic.com'
const ADMIN_URL = '#/admin'
const ADMIN_RETURN_URL = 'http://127.0.0.1:8882/admin'
const showAdminReturnLink = new URLSearchParams(window.location.search).get('returnAdmin') === '1'
const pathSongMatch = window.location.pathname.match(/^\/song\/(\d+)\/?$/)
const PRICE = 50000
const QR_URL = import.meta.env.VITE_PAYMENT_QR_IMAGE_URL
  || 'https://img.vietqr.io/image/vib-197019779-compact2.png?amount=50000&addInfo=KhanhMelody+Tai+nhac'

const state = {
  songs: [],
  downloads: [],
  playingId: null,
  playingUrl: '',
  sharedSongId: pathSongMatch?.[1] || new URLSearchParams(window.location.search).get('song'),
  autoplayRequested: new URLSearchParams(window.location.search).get('autoplay') === '1',
  installPrompt: null,
  showInstallHelp: false,
  busy: false,
  adminUnlocked: false,
  adminToken: '',
  adminSessionLoading: false,
  adminTab: 'songs',
  adminSongs: [],
  tiktokConnected: false,
  tiktokUsername: '',
  tiktokPosts: [],
  tiktokActions: {},
  claims: [],
  customers: [],
  wallets: [],
  revenue: null,
  visitSummary: null,
  exportSong: null,
  exportPreviewUrl: '',
  toast: '',
}

const root = document.querySelector('#app')
let activeHls = null

function escapeHtml(value = '') {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character])
}

async function request(path, options = {}, token = '') {
  const headers = new Headers(options.headers || {})
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers })
  const text = await response.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = null }
  if (!response.ok) {
    const unavailable = [502, 503, 504].includes(response.status)
    const message = data?.error || (unavailable
      ? `Máy chủ API tạm thời không khả dụng (HTTP ${response.status}). Vui lòng thử lại sau.`
      : text.trim() || `Máy chủ trả về HTTP ${response.status}`)
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  if (text && data === null) throw new Error('Phản hồi máy chủ không hợp lệ')
  return data
}

function notify(message) {
  state.toast = message
  const toast = document.querySelector('#toast')
  if (toast) {
    toast.textContent = message
    toast.hidden = false
    window.setTimeout(() => { toast.hidden = true }, 4000)
  }
}

function money(value) {
  return `${Number(value || 0).toLocaleString('vi-VN')}đ`
}

function renderPublic() {
  updatePublicMetadata()
  root.innerHTML = `
    <div class="site-shell">
      <header class="topbar">
        <a class="brand" href="#/">Khanh<span>Melody</span></a>
        <nav class="top-actions">
          <a class="text-link" href="#catalog">Khám phá</a>
          ${showAdminReturnLink ? `<a class="admin-link" href="${ADMIN_RETURN_URL}">Quay lại Admin</a>` : ''}
          <a class="shotcut-link" href="https://www.shotcut.org/download/" target="_blank" rel="noopener noreferrer">Cài đặt Shotcut</a>
          <button class="install-button" data-action="install-app">Cài đặt</button>
          <button class="quiet-button" data-action="exit-app" aria-label="Đóng ứng dụng">Thoát</button>
          ${isLocalAdminHost ? `<a class="admin-link" href="${ADMIN_URL}">Quản trị</a>` : ''}
        </nav>
      </header>
      <main>
        <section class="hero">
          <div class="hero-copy">
            <p class="eyebrow">ÂM NHẠC CỦA BẠN</p>
            <h1>Nghe nhạc trực tuyến.<br /><span>Khám phá giai điệu bạn yêu thích.</span></h1>
            <p class="hero-description">Khám phá bài hát mới và nghe nhạc miễn phí ngay trên trình duyệt. Không cần tạo tài khoản.</p>
            <a class="primary-button" href="#catalog">Khám phá bài hát <span aria-hidden="true">↓</span></a>
            <a class="shotcut-cta" href="https://www.shotcut.org/download/" target="_blank" rel="noopener noreferrer">Cài đặt Shotcut <span aria-hidden="true">↗</span></a>
          </div>
          <div class="hero-art" aria-hidden="true">
            <div class="vinyl"><div class="vinyl-center">KM</div></div>
            <div class="equalizer"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
          </div>
        </section>
        <section id="catalog" class="catalog-section">
          <div class="section-heading">
            <div><p class="eyebrow">DANH SÁCH</p><h2>Bài hát mới nhất</h2></div>
            <div class="section-actions">
              <button class="quiet-button" data-action="share">Chia sẻ</button>
              <button class="quiet-button" data-action="refresh">Làm mới</button>
            </div>
          </div>
          <div id="song-list" class="song-grid">${renderSongCards()}</div>
        </section>
        <section class="seo-content" aria-labelledby="about-music">
          <h2 id="about-music">Khám phá và nghe nhạc trực tuyến trên KhanhMelody</h2>
          <p>KhanhMelody là nơi bạn khám phá danh sách bài hát, xem thông tin nghệ sĩ và nghe nhạc trực tuyến ngay trên trình duyệt. Chọn một bài trong <a href="#catalog">danh sách nhạc</a> để bắt đầu phát; bạn không cần tạo tài khoản.</p>
          <h3>Danh sách bài hát được cập nhật thường xuyên</h3>
          <p>Catalog hiển thị các bài hát mới nhất cùng tên nghệ sĩ và thông tin album khi có. Hãy quay lại hoặc dùng nút làm mới để xem danh sách hiện tại.</p>
          <h3>Nghe nhạc và tải bài hát</h3>
          <p>Chọn nút phát để nghe nhạc trực tuyến trên điện thoại hoặc máy tính. Để tải bài hát, chọn nút tải bên cạnh bài hát và làm theo hướng dẫn hiển thị trên trang.</p>
        </section>
      </main>
      <footer class="footer"><span>KhanhMelody</span><span>Nghe nhạc công khai · Không cần đăng nhập</span></footer>
      ${state.playingUrl ? `<div class="player-bar"><div><strong>${escapeHtml(state.songs.find((song) => song.id === state.playingId)?.title || 'Đang phát')}</strong><span>${escapeHtml(state.songs.find((song) => song.id === state.playingId)?.artist || '')}</span></div><audio controls autoplay></audio></div>` : ''}
      ${renderPaymentModal()}
      ${renderInstallHelp()}
      <div id="toast" class="toast" role="status" hidden></div>
    </div>`
  attachAudioPlayer()
}

async function attachAudioPlayer() {
  activeHls?.destroy()
  activeHls = null
  const audio = root.querySelector('.player-bar audio')
  if (!audio || !state.playingUrl) return
  const streamUrl = state.playingUrl
  audio.addEventListener('ended', playNextSong)

  let Hls
  try {
    ({ default: Hls } = await import('hls.js'))
  } catch (error) {
    console.error('Could not load HLS playback support.', error)
    if (audio.canPlayType('application/vnd.apple.mpegurl')) {
      audio.src = streamUrl
      audio.play().catch(() => notify('Trình duyệt đã chặn tự động phát. Chạm nút phát để nghe bài hát.'))
    } else {
      notify('Không thể tải bộ giải mã HLS để phát nhạc.')
    }
    return
  }
  if (!audio.isConnected || state.playingUrl !== streamUrl) return

  if (Hls.isSupported()) {
    activeHls = new Hls()
    activeHls.on(Hls.Events.ERROR, (_event, data) => {
      if (data.fatal) notify('Không thể phát luồng nhạc từ Cloudflare.')
    })
    activeHls.loadSource(streamUrl)
    activeHls.attachMedia(audio)
    activeHls.on(Hls.Events.MANIFEST_PARSED, () => {
      audio.play().catch(() => notify('Trình duyệt đã chặn tự động phát. Chạm nút phát để nghe bài hát.'))
    })
  } else if (audio.canPlayType('application/vnd.apple.mpegurl')) {
    audio.src = streamUrl
    audio.play().catch(() => notify('Trình duyệt đã chặn tự động phát. Chạm nút phát để nghe bài hát.'))
  } else {
    notify('Trình duyệt này không hỗ trợ phát HLS.')
  }
}

function renderInstallHelp() {
  if (!state.showInstallHelp) return ''
  const isAppleMobile = /iPhone|iPad|iPod/i.test(navigator.userAgent)
  const instructions = isAppleMobile
    ? 'Trong Safari, chạm nút Chia sẻ rồi chọn “Thêm vào Màn hình chính”.'
    : 'Mở menu trình duyệt (dấu ⋮ hoặc ⋯), chọn “Cài đặt KhanhMelody” hoặc “Thêm vào màn hình chính”.'
  return `<div class="modal-backdrop" data-action="close-install-help">
    <section class="install-card" role="dialog" aria-modal="true" aria-labelledby="install-title">
      <button type="button" class="modal-close" data-action="close-install-help" aria-label="Đóng">×</button>
      <p class="eyebrow">TRUY CẬP NHANH</p>
      <h2 id="install-title">Thêm KhanhMelody vào màn hình chính</h2>
      <p class="muted">${instructions}</p>
      <button type="button" class="primary-button full-width" data-action="close-install-help">Đã hiểu</button>
    </section>
  </div>`
}

function renderSongCards() {
  if (!state.songs.length) {
    return `<div class="empty-state"><div class="empty-icon">♫</div><h3>Chưa có bài hát</h3><p>Bài hát sẽ xuất hiện khi danh sách nhạc được cập nhật.</p></div>`
  }
  return state.songs.map((song, index) => {
    const downloaded = state.downloads.includes(song.id)
    const shared = String(song.id) === state.sharedSongId
    return `<article id="song-${escapeHtml(song.id)}" class="song-card${shared ? ' shared-song' : ''}">
      <div class="cover cover-${index % 5}"><span>♫</span><small>${escapeHtml((song.genre || 'MUSIC').toUpperCase())}</small></div>
      <div class="song-info"><h3><a class="song-title-link" href="/song/${encodeURIComponent(song.id)}">${escapeHtml(song.title)}</a></h3><p>${escapeHtml(song.artist)}</p>
        <div class="song-meta"><span>${escapeHtml(song.album || 'KhanhMelody')}</span></div>
      </div>
      <div class="song-actions">
        <button class="icon-button" data-action="play" data-id="${song.id}" aria-label="Nghe ${escapeHtml(song.title)}">${state.playingId === song.id ? 'Ⅱ' : '▶'}</button>
        <button class="share-song-button" data-action="share-song" data-id="${song.id}" aria-label="Chia sẻ bài ${escapeHtml(song.title)}">↗ Chia sẻ</button>
        <button class="download-button" data-action="download" data-id="${song.id}">${downloaded ? 'Tải lại' : 'Tải bài hát'}</button>
      </div>
    </article>`
  }).join('')
}

function renderPaymentModal() {
  const song = state.paymentSong
  if (!song) return ''
  return `<div class="modal-backdrop" data-action="dismiss-payment">
    <form id="payment-form" class="payment-card">
      <button type="button" class="modal-close" data-action="close-payment" aria-label="Đóng">×</button>
      <p class="eyebrow">TẢI BÀI HÁT</p><h2>${escapeHtml(song.title)}</h2><p class="muted">${escapeHtml(song.artist)}</p>
      <img class="qr-image" src="${escapeHtml(QR_URL)}" alt="Mã QR chuyển khoản" />
      <p class="qr-hint">Quét mã bằng ứng dụng ngân hàng để chuyển khoản.</p>
      <label>Tên người chuyển khoản<input name="customer_name" maxlength="100" required autocomplete="name" /></label>
      <label>Số điện thoại<input name="phone" type="tel" inputmode="tel" maxlength="20" required autocomplete="tel" placeholder="Ví dụ: 0912345678" /></label>
      <label>Mã giao dịch ngân hàng<input name="transfer_reference" maxlength="120" required /></label>
      <p class="notice">Khi gửi thông tin, ứng dụng sẽ mở tải ngay. Thông tin này chưa được ngân hàng xác minh.</p>
      <button class="primary-button full-width" type="submit" ${state.busy ? 'disabled' : ''}>${state.busy ? 'Đang gửi…' : 'Tôi đã chuyển — gửi và tải'}</button>
    </form>
  </div>`
}

function renderAdmin() {
  document.title = 'KhanhMelody — Quản trị'
  if (!state.adminUnlocked) {
    root.innerHTML = `<main class="admin-login-wrap"><section class="login-card">
        <p class="eyebrow">KHU VỰC QUẢN TRỊ</p><h1>Đang kết nối máy chủ</h1>
        <p class="muted">Admin chỉ mở trên máy chủ khi backend hiện có đang chạy.</p>
        <a class="back-link" href="${PUBLIC_SITE_URL}/?returnAdmin=1">← Trở về trang công khai</a>
      </section><div id="toast" class="toast" role="status" hidden></div></main>`
    return
  }
  const tabNames = { songs: 'Bài hát', claims: 'Xác nhận tải', revenue: 'Doanh thu', wallets: 'Ví khách hàng', visits: 'Khách truy cập' }
  root.innerHTML = `<div class="admin-shell">
    <header class="topbar"><a class="brand" href="${PUBLIC_SITE_URL}/?returnAdmin=1">Khanh<span>Melody</span> <small>ADMIN</small></a>
      <div class="top-actions"><a class="text-link" href="${PUBLIC_SITE_URL}/?returnAdmin=1">Trang công khai</a></div>
    </header>
    <main class="admin-main"><div class="admin-title"><div><p class="eyebrow">TRUNG TÂM QUẢN TRỊ</p><h1>Quản lý KhanhMelody</h1></div><button class="quiet-button" data-action="admin-refresh">Làm mới</button></div>
      <div class="admin-tabs">${Object.entries(tabNames).map(([id, name]) => `<button class="${state.adminTab === id ? 'selected' : ''}" data-action="admin-tab" data-tab="${id}">${name}</button>`).join('')}</div>
      <section id="admin-content">${renderAdminContent()}</section>
    </main><div id="toast" class="toast" role="status" hidden></div></div>${renderExportDialog()}`
}

function renderExportDialog() {
  const song = state.exportSong
  if (!song) return ''
  return `<div class="modal-backdrop">
    <form id="export-form" class="export-card" data-song-id="${song.id}">
      <button type="button" class="modal-close" data-action="close-export" aria-label="Đóng">×</button>
      <p class="eyebrow">TẠO VIDEO ÂM NHẠC</p>
      <h2>Xuất MP4: ${escapeHtml(song.title)}</h2>
      <p class="muted">Chọn một trong hai hình nền. Video ngắn tự lặp đến hết bài; chuyển động theo nhịp và sóng âm đồng bộ trực tiếp với bản nhạc.</p>
      <fieldset class="export-backgrounds">
        <legend>1. Chọn hình nền video</legend>
        <input type="radio" name="background_mode" value="default" checked />
        <input type="radio" name="background_mode" value="upload" />
        <button class="background-option-button selected" type="button" data-action="choose-background" data-mode="default"><span class="background-option-icon">KM</span><span><strong>Nền mặc định KhanhMelody</strong><small>Đĩa than, màu sắc và sóng nhạc theo giao diện website</small></span></button>
        <button class="background-option-button" type="button" data-action="choose-background" data-mode="upload"><span class="background-option-icon">▶</span><span><strong>${song.video_url ? 'Chọn video của bạn' : 'Tải video nền lên'}</strong><small>${song.video_url ? 'Dùng video đã lưu hoặc chọn tệp khác trên thiết bị' : 'Chọn video từ thiết bị để làm hình nền'}</small></span></button>
      </fieldset>
      <div id="export-default-preview" class="export-default-preview"><div class="preview-vinyl"><span>KM</span></div><div class="preview-equalizer"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><strong>Khanh<span>Melody</span></strong></div>
      <label class="file-field export-field" id="export-video-field" hidden>Chọn video nền<input id="export-video-file" name="video_file" type="file" accept=".mp4,.webm,.mov,video/*" /></label>
      ${song.video_url ? '<p id="export-saved-video-note" class="muted" hidden>Đã có video nền riêng được lưu cho bài hát; nếu không chọn tệp mới, video đã lưu sẽ được sử dụng.</p>' : ''}
      <div id="export-video-preview" class="export-video-preview" hidden></div>
      <label class="export-field">Nhịp BPM (để trống tự phân tích từ nhạc)<input name="bpm" type="number" min="40" max="240" step="1" placeholder="Tự động" /></label>
      <p class="export-progress muted" aria-live="polite"></p>
      <button class="primary-button full-width" type="submit">Chuyển bài hát sang MP4</button>
    </form>
  </div>`
}

function clearAdminSession() {
  state.adminToken = ''
  state.adminUnlocked = false
  state.adminSongs = []
  state.claims = []
  state.customers = []
  state.wallets = []
  state.revenue = null
  state.visitSummary = null
}

function renderAdminContent() {
  if (state.adminTab === 'songs') return renderAdminSongs()
  if (state.adminTab === 'claims') return renderAdminClaims()
  if (state.adminTab === 'revenue') return renderRevenue()
  if (state.adminTab === 'wallets') return renderWallets()
  if (state.adminTab === 'visits') return renderVisitSummary()
  return ''
}

function renderAdminSongs() {
  const postBySong = new Map(state.tiktokPosts.map((post) => [Number(post.song_id), post]))
  const tiktokStatus = (post) => ({
    posted: 'Đã gửi riêng tư',
    uploaded: 'TikTok đang xử lý',
    processing: 'Đang tạo video',
    converted: 'MP4 đã sẵn sàng',
    downloaded: 'Đã tải MP4',
    failed: 'Lần đăng trước thất bại',
  }[post?.status] || 'Chưa đăng')
  return `<div class="admin-panel">
    <h2>Tải bài hát lên</h2>
    <form id="upload-form" class="upload-grid">
      <label>Tên bài hát<input name="title" maxlength="255" required /></label>
      <label>Ca sĩ<input name="artist" maxlength="255" required /></label>
      <label>Album<input name="album" maxlength="255" /></label>
      <label>Thể loại<input name="genre" maxlength="50" /></label>
      <label>Giá tải<select name="price"><option value="50000">50.000đ</option><option value="0">Miễn phí</option></select></label>
      <label class="file-field">Tệp âm thanh<input name="file" type="file" accept=".mp3,.wav,.ogg,.m4a,.flac,audio/*" required /></label>
      <label class="file-field">Nền video tùy chỉnh (không bắt buộc)<input name="video_file" type="file" accept=".mp4,.webm,.mov,video/*" /></label>
      <button class="primary-button" type="submit" ${state.busy ? 'disabled' : ''}>${state.busy ? 'Đang tải lên…' : 'Tải lên và đăng bài'}</button>
    </form>
  </div>
  <div class="admin-panel"><div class="panel-heading"><div><h2>Tạo video đăng TikTok</h2><p class="muted">Đây là luồng TikTok riêng. Muốn chọn hình nền và xuất video nhạc, dùng nút “Chọn nền &amp; xuất MP4” trong danh sách bài hát bên dưới.</p></div>
    ${state.tiktokConnected
      ? `<span class="badge">${state.tiktokUsername ? `@${escapeHtml(state.tiktokUsername)}` : 'Đã kết nối TikTok'}</span>`
      : '<button class="quiet-button" data-action="tiktok-connect">Kết nối TikTok</button>'}
  </div>
    <div class="table-wrap"><table><thead><tr><th>Bài hát</th><th>Trạng thái</th><th>Chọn hành động</th><th>Thực thi</th></tr></thead><tbody>${state.adminSongs.map((song) => {
      const post = postBySong.get(Number(song.id))
      const needsConversion = !post || ['failed', 'downloaded'].includes(post.status)
      const canChooseAction = post?.status === 'converted'
      const action = state.tiktokActions[song.id] || ''
      const alreadyPosted = post && ['posted', 'uploaded', 'processing'].includes(post.status)
      return `<tr>
        <td>${escapeHtml(song.title)} — ${escapeHtml(song.artist)}</td>
        <td title="${escapeHtml(post?.error_message || '')}">${tiktokStatus(post)}${alreadyPosted ? `<br><button class="quiet-button" data-action="tiktok-status" data-id="${post.id}">Kiểm tra</button>` : ''}</td>
        <td>${needsConversion
          ? `<button class="quiet-button" data-action="tiktok-convert" data-id="${song.id}" ${state.busy ? 'disabled' : ''}>Tạo MP4 cho TikTok</button>`
          : canChooseAction ? `<label><input type="radio" name="tiktok-action-${song.id}" value="tiktok" data-song-id="${song.id}" ${action === 'tiktok' ? 'checked' : ''}> Đăng lên TikTok</label>
            <label><input type="radio" name="tiktok-action-${song.id}" value="download" data-song-id="${song.id}" ${action === 'download' ? 'checked' : ''}> Tải về thiết bị</label>`
            : alreadyPosted ? 'Không đăng trùng' : '—'}</td>
        <td>${canChooseAction
          ? `<button class="primary-button" data-action="tiktok-execute" data-id="${song.id}" ${state.busy || !action ? 'disabled' : ''}>Thực thi</button>`
          : '—'}</td>
      </tr>`
    }).join('')}</tbody></table></div>
  </div>
  <div class="admin-panel"><h2>Danh sách bài hát (${state.adminSongs.length})</h2>
    ${state.adminSongs.length ? `<div class="table-wrap"><table><thead><tr><th>Bài hát</th><th>Ca sĩ</th><th>Giá</th><th>Lượt nghe</th><th>Lượt tải</th><th></th></tr></thead><tbody>${state.adminSongs.map((song) => `<tr><td>${escapeHtml(song.title)}</td><td>${escapeHtml(song.artist)}</td><td>${Number(song.price) ? money(PRICE) : 'Miễn phí'}</td><td>${Number(song.play_count || 0).toLocaleString('vi-VN')}</td><td>${Number(song.download_count || 0).toLocaleString('vi-VN')}</td><td><button class="primary-button" data-action="export-song" data-id="${song.id}" ${state.busy ? 'disabled' : ''}>Chọn nền &amp; xuất MP4</button> <button class="danger-button" data-action="delete-song" data-id="${song.id}">Xóa</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có bài hát. Tải bài đầu tiên bằng biểu mẫu phía trên.</p>'}
  </div>`
}

function renderAdminClaims() {
  return `<div class="admin-panel"><div class="panel-heading"><div><h2>Khách xác nhận đã chuyển</h2><p class="muted">Đây là thông tin khách tự khai, chưa được ngân hàng xác minh.</p></div><span class="badge">${state.claims.length} gần nhất</span></div>
    ${state.customers.length ? `<div class="table-wrap"><table><thead><tr><th>Số điện thoại</th><th>Số lần gửi</th><th>Trạng thái</th><th></th></tr></thead><tbody>${state.customers.map((customer) => `<tr><td>${escapeHtml(customer.phone)}</td><td>${customer.claims_count}</td><td>${customer.is_blocked ? 'Đã khóa' : 'Hoạt động'}</td><td><button class="danger-button" data-action="block-customer" data-phone="${escapeHtml(customer.phone)}" ${customer.is_blocked ? 'disabled' : ''}>${customer.is_blocked ? 'Đã khóa' : 'Khóa vĩnh viễn'}</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có xác nhận tải nào.</p>'}
  </div>
  <div class="admin-panel"><h2>Lịch sử xác nhận</h2>
    ${state.claims.length ? `<div class="table-wrap"><table><thead><tr><th>Thời gian</th><th>Khách</th><th>Điện thoại</th><th>Bài hát</th><th>Mã giao dịch</th><th>Số tiền</th><th>Thanh toán</th></tr></thead><tbody>${state.claims.map((claim) => `<tr><td>${new Date(claim.created_at).toLocaleString('vi-VN')}</td><td>${escapeHtml(claim.customer_name)}</td><td>${escapeHtml(claim.customer_phone)}</td><td>${escapeHtml(claim.song_title)}</td><td>${escapeHtml(claim.transfer_reference)}</td><td>${money(claim.amount)}</td><td>${claim.payment_verified ? 'Đã xác minh' : 'Chưa xác minh'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có xác nhận tải nào.</p>'}
  </div>`
}

function renderRevenue() {
  if (!state.revenue) return '<div class="admin-panel"><p>Đang tải doanh thu…</p></div>'
  return `<div class="stats-grid"><article class="stat-card"><span>Doanh thu đã xác minh</span><strong>${money(state.revenue.total_revenue)}</strong></article><article class="stat-card"><span>Giao dịch đã ghi sổ</span><strong>${Number(state.revenue.total_transactions || 0).toLocaleString('vi-VN')}</strong></article></div>
    <div class="admin-panel"><h2>Giao dịch ghi nhận</h2><p class="muted">Thông tin xác nhận khách tự khai không được tính là doanh thu.</p>
      ${state.revenue.transactions?.length ? `<div class="table-wrap"><table><thead><tr><th>Ngày</th><th>Bài hát</th><th>Số tiền</th><th>Loại</th></tr></thead><tbody>${state.revenue.transactions.map((transaction) => `<tr><td>${new Date(transaction.created_at).toLocaleString('vi-VN')}</td><td>${escapeHtml(transaction.song_title || '—')}</td><td>${money(transaction.amount)}</td><td>${escapeHtml(transaction.transaction_type)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có giao dịch đã xác minh.</p>'}
    </div>`
}

function renderWallets() {
  return `<div class="admin-panel"><h2>Ví khách hàng</h2>
    ${state.wallets.length ? `<div class="table-wrap"><table><thead><tr><th>Tài khoản</th><th>Số dư</th><th>Trạng thái</th><th>Thao tác</th></tr></thead><tbody>${state.wallets.map((wallet) => `<tr><td>${escapeHtml(wallet.username)}</td><td>${money(wallet.balance)}</td><td>${wallet.is_active ? 'Hoạt động' : 'Đã khóa'}</td><td class="wallet-actions"><button data-action="wallet-action" data-operation="topup" data-id="${wallet.id}">Nạp</button><button data-action="wallet-action" data-operation="deduct" data-id="${wallet.id}">Trừ</button><button data-action="wallet-action" data-operation="toggle-status" data-id="${wallet.id}">${wallet.is_active ? 'Khóa ví' : 'Mở ví'}</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có ví khách hàng.</p>'}
  </div>`
}

function renderVisitSummary() {
  if (!state.visitSummary) return '<div class="admin-panel"><p>Đang tải thống kê khách truy cập…</p></div>'
  const summary = state.visitSummary
  const metrics = [
    ['Hôm nay', summary.today],
    ['Lũy kế tuần này', summary.week_to_date],
    ['Lũy kế tháng này', summary.month_to_date],
    ['Lũy kế năm nay', summary.year_to_date],
    ['Tổng lượt từ trước đến nay', summary.all_time],
  ]
  const history = [...summary.daily_history].reverse()
  return `<div class="stats-grid">${metrics.map(([label, count]) => `<article class="stat-card"><span>${label}</span><strong>${Number(count).toLocaleString('vi-VN')}</strong><span>lượt khách</span></article>`).join('')}</div>
    <div class="admin-panel"><h2>Lượt khách theo ngày (30 ngày gần nhất)</h2>
      ${history.length ? `<div class="table-wrap"><table><thead><tr><th>Ngày</th><th>Lượt khách</th></tr></thead><tbody>${history.map((day) => `<tr><td>${new Date(`${day.date}T12:00:00`).toLocaleDateString('vi-VN')}</td><td>${Number(day.visits).toLocaleString('vi-VN')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Chưa có lượt khách được ghi nhận.</p>'}
    </div>`
}

function updatePublicMetadata() {
  const song = state.songs.find((item) => String(item.id) === String(state.sharedSongId))
  const title = song
    ? `${song.title} — ${song.artist || 'KhanhMelody'} | KhanhMelody`
    : 'KhanhMelody — Nghe nhạc trực tuyến, khám phá bài hát'
  const description = song
    ? `Nghe ${song.title}${song.artist ? ` của ${song.artist}` : ''} trên KhanhMelody. Khám phá bài hát và nghe nhạc trực tuyến.`
    : 'Nghe nhạc trực tuyến miễn phí trên KhanhMelody. Khám phá bài hát mới và phát nhạc ngay trên trình duyệt.'
  const canonicalUrl = song
    ? `${window.location.origin}/song/${encodeURIComponent(song.id)}`
    : `${window.location.origin}/`

  document.title = title
  const descriptionMeta = document.querySelector('meta[name="description"]')
  if (descriptionMeta) descriptionMeta.content = description
  const canonical = document.querySelector('link[rel="canonical"]')
  if (canonical) canonical.href = canonicalUrl
  for (const selector of ['meta[property="og:title"]', 'meta[name="twitter:title"]']) {
    const meta = document.querySelector(selector)
    if (meta) meta.content = title
  }
  for (const selector of ['meta[property="og:description"]', 'meta[name="twitter:description"]']) {
    const meta = document.querySelector(selector)
    if (meta) meta.content = description
  }
  const ogUrl = document.querySelector('meta[property="og:url"]')
  if (ogUrl) ogUrl.content = canonicalUrl
}

async function loadSongs() {
  if (!isLocalAdminHost && !STREAM_CATALOG_URL) {
    throw new Error('Thiếu cấu hình VITE_STREAM_PUBLIC_URL cho kho nhạc Cloudflare.')
  }
  const catalogUrl = isLocalAdminHost ? `${API_BASE}/public/catalog` : STREAM_CATALOG_URL
  const response = await fetch(catalogUrl, { cache: 'no-store' })
  if (!response.ok) throw new Error(`Không thể tải danh sách nhạc (HTTP ${response.status}).`)
  const data = await response.json()
  if (!Array.isArray(data) || data.some((song) => !song.stream_url)) {
    throw new Error('Danh sách nhạc không đúng định dạng.')
  }
  state.songs = data.map((song) => ({
    ...song,
    stream_url: isLocalAdminHost
      ? song.stream_url
      : `${STREAM_PUBLIC_URL}${new URL(song.stream_url).pathname}`,
  }))
  if (!isAdminRoute()) {
    renderPublic()
    focusSharedSong()
  }
}

function focusSharedSong() {
  if (!state.sharedSongId) return
  const song = state.songs.find((item) => String(item.id) === state.sharedSongId)
  if (!song) {
    state.sharedSongId = null
    return
  }
  window.setTimeout(() => {
    document.getElementById(`song-${song.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    if (state.autoplayRequested) {
      state.autoplayRequested = false
      playSong(Number(song.id))
    }
  }, 0)
}

async function shareSong(id) {
  const song = state.songs.find((item) => String(item.id) === String(id))
  if (!song) {
    notify('Không tìm thấy bài hát để chia sẻ.')
    return
  }
  const url = new URL(`/song/${encodeURIComponent(song.id)}`, PUBLIC_SITE_URL)
  url.searchParams.set('autoplay', '1')
  const shareData = {
    title: `${song.title} — KhanhMelody`,
    text: `Nghe "${song.title}"${song.artist ? ` của ${song.artist}` : ''} trên KhanhMelody: ${url.href}`,
    url: url.href,
  }
  if (navigator.share) {
    try {
      await navigator.share(shareData)
      return
    } catch (error) {
      if (error.name === 'AbortError') return
    }
  }
  try {
    if (!navigator.clipboard?.writeText) throw new Error('Clipboard API is unavailable')
    await navigator.clipboard.writeText(`${shareData.text}\n${shareData.url}`)
    notify('Đã sao chép liên kết bài hát để gửi cho bạn bè.')
  } catch {
    const copied = window.prompt('Sao chép liên kết bài hát để chia sẻ:', `${shareData.text}\n${shareData.url}`)
    if (copied !== null) notify('Hãy gửi liên kết bài hát này cho bạn bè.')
  }
}

async function loadAdminTab() {
  if (!isLocalAdminHost || !state.adminUnlocked || !state.adminToken) return
  try {
    if (state.adminTab === 'songs') {
      const [songs, tiktok] = await Promise.all([
        request('/admin/songs', {}, state.adminToken),
        request('/admin/tiktok/status', {}, state.adminToken),
      ])
      state.adminSongs = songs
      state.tiktokConnected = tiktok.connected
      state.tiktokUsername = tiktok.username || ''
      state.tiktokPosts = tiktok.posts || []
    } else if (state.adminTab === 'claims') {
      const data = await request('/admin/guest-downloads', {}, state.adminToken)
      state.claims = data.claims
      state.customers = data.customers
    } else if (state.adminTab === 'revenue') {
      state.revenue = await request('/admin/revenue', {}, state.adminToken)
    } else if (state.adminTab === 'wallets') {
      state.wallets = await request('/admin/wallets', {}, state.adminToken)
    } else if (state.adminTab === 'visits') {
      state.visitSummary = await request('/admin/visits', {}, state.adminToken)
    }
  } finally {
    state.busy = false
    renderAdmin()
  }
}

function handleAdminLoadError(error) {
  state.busy = false
  if (error.status === 401) {
    clearAdminSession()
    renderAdmin()
    notify('Phiên quản trị không còn hợp lệ. Hãy tải lại giao diện Admin trên máy chủ.')
    return
  }
  renderAdmin()
  notify(error.message)
}

async function playSong(id) {
  const song = state.songs.find((item) => String(item.id) === String(id))
  if (!song?.stream_url) {
    notify('Bài hát chưa có luồng phát HLS trên Cloudflare.')
    return
  }
  state.playingId = song.id
  state.playingUrl = song.stream_url
  renderPublic()
}

function createVisitorId() {
  if (crypto.randomUUID) return crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

async function recordPublicVisit() {
  if (isLocalAdminHost || location.hash.startsWith('#/admin')) return
  try {
    let visitorId = localStorage.getItem('khanhmelody-visitor-id')
    if (!visitorId) {
      visitorId = createVisitorId()
      localStorage.setItem('khanhmelody-visitor-id', visitorId)
    }
    await request('/public/visits', {
      method: 'POST',
      body: JSON.stringify({ visitor_id: visitorId }),
    })
  } catch (error) {
    console.error('Could not record public website visit.', error)
  }
}

function playNextSong() {
  const currentIndex = state.songs.findIndex((song) => song.id === state.playingId)
  const nextSong = state.songs[currentIndex + 1]
  if (nextSong) playSong(nextSong.id)
}

function openDownload(id) {
  const song = state.songs.find((item) => item.id === id)
  if (!song) return
  if (Number(song.price || 0) <= 0) {
    downloadSong(song, {})
    return
  }
  state.paymentSong = song
  renderPublic()
}

async function downloadSong(song, formData) {
  const downloadWindow = window.open('about:blank', '_blank')
  state.busy = true
  try {
    const data = await request(`/public/songs/${song.id}/download`, {
      method: 'POST',
      body: JSON.stringify(Number(song.price || 0) > 0 ? {
        customer_name: formData.customer_name,
        phone: formData.phone,
        transfer_reference: formData.transfer_reference,
        amount: PRICE,
      } : {}),
    })
    if (downloadWindow) {
      downloadWindow.opener = null
      downloadWindow.location = data.stream_url
    } else {
      window.location.assign(data.stream_url)
    }
    state.downloads = [...new Set([...state.downloads, song.id])]
    state.paymentSong = null
    renderPublic()
    notify('Đã gửi xác nhận. Giao dịch chưa được ngân hàng xác minh.')
  } catch (error) {
    downloadWindow?.close()
    notify(error.message)
  } finally { state.busy = false }
}

async function openLocalAdminSession() {
  if (!isLocalAdminHost || state.adminToken || state.adminSessionLoading) return
  state.adminSessionLoading = true
  try {
    const data = await request('/admin/local-session', { method: 'POST' })
    state.adminToken = data.access_token
    state.adminUnlocked = true
    await loadAdminTab()
  } catch (error) {
    state.busy = false
    renderAdmin()
    notify('Admin chỉ khả dụng trên máy chủ đang chạy dịch vụ quản lý.')
  } finally {
    state.adminSessionLoading = false
  }
}

async function uploadSong(form) {
  const file = form.elements.namedItem('file').files[0]
  const videoFile = form.elements.namedItem('video_file').files[0]
  const values = new FormData(form)
  if (!file) return
  state.busy = true
  renderAdmin()
  try {
    const upload = new FormData()
    upload.append('file', file)
    const uploaded = await request('/upload/r2', { method: 'POST', body: upload }, state.adminToken)
    let videoKey = null
    if (videoFile) {
      const videoUpload = new FormData()
      videoUpload.append('file', videoFile)
      const uploadedVideo = await request('/upload/r2', { method: 'POST', body: videoUpload }, state.adminToken)
      videoKey = uploadedVideo.objectKey
    }
    await request('/admin/songs', {
      method: 'POST',
      body: JSON.stringify({
        title: String(values.get('title')).trim(),
        artist: String(values.get('artist')).trim(),
        album: String(values.get('album') || '').trim(),
        genre: String(values.get('genre') || '').trim(),
        price: Number(values.get('price')),
        audio_url: uploaded.objectKey,
        video_url: videoKey,
      }),
    }, state.adminToken)
    state.busy = false
    await loadAdminTab()
    notify('Đã tải lên và đăng bài hát.')
  } catch (error) {
    state.busy = false
    renderAdmin()
    notify(error.message)
  }
}

async function handleClick(event) {
  const button = event.target.closest('[data-action]')
  if (!button) return
  const action = button.dataset.action
  if (action === 'dismiss-payment' && event.target === button) {
    state.paymentSong = null
    renderPublic()
  } else if (action === 'close-payment') {
    state.paymentSong = null
    renderPublic()
  } else if (action === 'close-install-help' && (button.dataset.action === 'close-install-help')) {
    state.showInstallHelp = false
    renderPublic()
  } else if (action === 'install-app') {
    if (state.installPrompt) {
      const installPrompt = state.installPrompt
      state.installPrompt = null
      try {
        await installPrompt.prompt()
        await installPrompt.userChoice
      } catch {
        state.showInstallHelp = true
        renderPublic()
      }
    } else {
      state.showInstallHelp = true
      renderPublic()
    }
  } else if (action === 'exit-app') {
    window.close()
    window.setTimeout(() => {
      if (!window.closed) notify('Trình duyệt không cho phép trang web tự đóng. Hãy đóng tab này để thoát.')
    }, 100)
  } else if (action === 'tiktok-connect') {
    try {
      const data = await request('/admin/tiktok/connect', {}, state.adminToken)
      window.location.assign(data.authorization_url)
    } catch (error) {
      notify(error.message)
    }
  } else if (action === 'tiktok-convert') {
    const song = state.adminSongs.find((item) => item.id === Number(button.dataset.id))
    if (!song) return
    state.busy = true
    renderAdmin()
    try {
      const result = await request(`/admin/tiktok/songs/${song.id}/convert`, { method: 'POST' }, state.adminToken)
      await loadAdminTab()
      notify(result.duplicate ? 'Đã có video hoặc bài đăng cùng tệp; không chuyển trùng.' : 'Đã chuyển bài hát sang MP4. Hãy chọn Đăng lên TikTok hoặc Tải về thiết bị, rồi bấm Thực thi.')
    } catch (error) {
      state.busy = false
      await loadAdminTab()
      notify(error.message)
    }
  } else if (action === 'tiktok-execute') {
    const song = state.adminSongs.find((item) => item.id === Number(button.dataset.id))
    if (!song) return
    const selectedAction = state.tiktokActions[song.id]
    if (!['tiktok', 'download'].includes(selectedAction)) {
      notify('Hãy chọn Đăng lên TikTok hoặc Tải về thiết bị trước.')
      return
    }
    if (selectedAction === 'tiktok' && !state.tiktokConnected) {
      notify('Hãy kết nối tài khoản TikTok trước khi đăng.')
      return
    }
    if (selectedAction === 'tiktok' && !window.confirm(`Xác nhận gửi "${song.title}" lên ${state.tiktokUsername ? `@${state.tiktokUsername}` : 'tài khoản TikTok đã kết nối'} ở chế độ RIÊNG TƯ?`)) return
    state.busy = true
    renderAdmin()
    try {
      if (selectedAction === 'tiktok') {
        await request(`/admin/tiktok/songs/${song.id}/publish`, { method: 'POST' }, state.adminToken)
        await loadAdminTab()
        notify('Đã gửi video tới TikTok ở chế độ riêng tư. Hãy kiểm tra trạng thái và duyệt trong TikTok.')
      } else {
        const post = state.tiktokPosts.find((item) => Number(item.song_id) === Number(song.id))
        if (!post) throw new Error('Không tìm thấy video MP4 đã chuyển. Hãy chuyển bài hát lại.')
        const response = await fetch(`${API_BASE}/admin/tiktok/posts/${post.id}/download`, {
          headers: { Authorization: `Bearer ${state.adminToken}` },
        })
        if (!response.ok) {
          const data = await response.json().catch(() => null)
          throw new Error(data?.error || `Không thể tải MP4 (HTTP ${response.status}).`)
        }
        const blob = await response.blob()
        const objectUrl = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = objectUrl
        link.download = `${song.title}.mp4`
        document.body.append(link)
        link.click()
        link.remove()
        URL.revokeObjectURL(objectUrl)
        await loadAdminTab()
        notify('Đã tải video MP4 về thiết bị.')
      }
    } catch (error) {
      state.busy = false
      await loadAdminTab()
      notify(error.message)
    }
  } else if (action === 'tiktok-status') {
    try {
      await request(`/admin/tiktok/posts/${button.dataset.id}/status`, { method: 'POST' }, state.adminToken)
      await loadAdminTab()
      notify('Đã cập nhật trạng thái TikTok.')
    } catch (error) {
      notify(error.message)
    }
  } else if (action === 'refresh') {
    try { await loadSongs() } catch (error) { notify(error.message) }
  } else if (action === 'share') {
    const shareData = {
      title: 'KhanhMelody — Nghe nhạc của bạn',
      text: 'Khám phá và nghe nhạc trên KhanhMelody.',
      url: new URL('/', PUBLIC_SITE_URL).href,
    }
    if (navigator.share) {
      try {
        await navigator.share(shareData)
        return
      } catch (error) {
        if (error.name === 'AbortError') return
      }
    }
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard API is unavailable')
      await navigator.clipboard.writeText(shareData.url)
      notify('Đã sao chép đường dẫn trang web.')
    } catch {
      const copied = window.prompt('Sao chép đường dẫn trang web:', shareData.url)
      if (copied !== null) {
        notify('Hãy gửi đường dẫn này cho bạn bè.')
      } else {
        notify('Không thể tự chia sẻ. Hãy sao chép đường dẫn trên thanh địa chỉ.')
      }
    }
  } else if (action === 'play') {
    await playSong(button.dataset.id)
  } else if (action === 'share-song') {
    await shareSong(button.dataset.id)
  } else if (action === 'download') {
    openDownload(Number(button.dataset.id))
  } else if (action === 'export-song') {
    const song = state.adminSongs.find((item) => Number(item.id) === Number(button.dataset.id))
    if (!song) return
    closeExportDialog()
    state.exportSong = song
    renderAdmin()
  } else if (action === 'close-export') {
    closeExportDialog()
    renderAdmin()
  } else if (action === 'choose-background') {
    const form = button.closest('#export-form')
    const mode = button.dataset.mode
    const radio = form?.querySelector(`input[name="background_mode"][value="${mode}"]`)
    if (!form || !radio) return
    radio.checked = true
    form.querySelectorAll('.background-option-button').forEach((option) => {
      option.classList.toggle('selected', option === button)
    })
    const upload = mode === 'upload'
    form.querySelector('#export-default-preview').hidden = upload
    form.querySelector('#export-video-field').hidden = !upload
    const preview = form.querySelector('#export-video-preview')
    preview.hidden = !upload || !state.exportPreviewUrl
    const savedVideoNote = form.querySelector('#export-saved-video-note')
    if (savedVideoNote) savedVideoNote.hidden = !upload || Boolean(state.exportPreviewUrl)
    if (upload && !state.exportPreviewUrl) form.querySelector('#export-video-file').click()
  } else if (action === 'admin-tab') {
    state.adminTab = button.dataset.tab
    state.revenue = null
    state.busy = true
    renderAdmin()
    try {
      await loadAdminTab()
    } catch (error) {
      state.busy = false
      renderAdmin()
      notify(error.message)
    }
  } else if (action === 'admin-refresh') {
    try { await loadAdminTab() } catch (error) { notify(error.message) }
  } else if (action === 'block-customer') {
    if (!window.confirm(`Khóa vĩnh viễn số ${button.dataset.phone} khỏi tải nhạc?`)) return
    try {
      await request(`/admin/guest-customers/${encodeURIComponent(button.dataset.phone)}/block`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Admin đã khóa khách tải nhạc' }),
      }, state.adminToken)
      await loadAdminTab()
      notify('Đã khóa số điện thoại này.')
    } catch (error) { notify(error.message) }
  } else if (action === 'delete-song') {
    const song = state.adminSongs.find((item) => item.id === Number(button.dataset.id))
    if (!song || !window.confirm(`Xóa bài hát "${song.title}"?`)) return
    try {
      await request(`/admin/songs/${song.id}`, { method: 'DELETE' }, state.adminToken)
      await loadAdminTab()
      notify('Đã xóa bài hát.')
    } catch (error) { notify(error.message) }
  } else if (action === 'wallet-action') {
    const walletId = Number(button.dataset.id)
    const operation = button.dataset.operation
    try {
      if (operation === 'toggle-status') {
        await request(`/admin/wallets/${walletId}/toggle-status`, { method: 'PUT' }, state.adminToken)
      } else {
        const amount = window.prompt(operation === 'topup' ? 'Số tiền nạp vào ví:' : 'Số tiền trừ khỏi ví:')
        if (amount === null) return
        const parsedAmount = Number(amount)
        if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) {
          notify('Vui lòng nhập số tiền hợp lệ.')
          return
        }
        await request(`/admin/wallets/${walletId}/${operation}`, {
          method: 'POST',
          body: JSON.stringify({ amount: parsedAmount }),
        }, state.adminToken)
      }
      await loadAdminTab()
      notify('Đã cập nhật ví khách hàng.')
    } catch (error) { notify(error.message) }
  }
}

async function handleSubmit(event) {
  event.preventDefault()
  const form = event.target
  if (form.id === 'payment-form') {
    if (!form.reportValidity()) return
    const values = Object.fromEntries(new FormData(form).entries())
    await downloadSong(state.paymentSong, values)
  } else if (form.id === 'upload-form') {
    if (!form.reportValidity()) return
    await uploadSong(form)
  } else if (form.id === 'export-form') {
    if (!form.reportValidity()) return
    await exportSong(form)
  }
}

function closeExportDialog() {
  if (state.exportPreviewUrl) URL.revokeObjectURL(state.exportPreviewUrl)
  state.exportPreviewUrl = ''
  state.exportSong = null
}

async function exportSong(form) {
  const song = state.adminSongs.find((item) => Number(item.id) === Number(form.dataset.songId))
  if (!song) return
  const values = new FormData(form)
  const mode = values.get('background_mode')
  const videoFile = form.elements.namedItem('video_file').files[0]
  const bpmValue = String(values.get('bpm') || '').trim()
  if (mode === 'upload' && !videoFile && !song.video_url) {
    notify('Hãy chọn video nền cần tải lên.')
    return
  }
  state.busy = true
  const submit = form.querySelector('[type="submit"]')
  const progress = form.querySelector('.export-progress')
  submit.disabled = true
  progress.textContent = 'Đang chuẩn bị video nền…'
  try {
    let videoUrl = mode === 'upload' ? song.video_url : null
    if (mode === 'upload' && videoFile) {
      const upload = new FormData()
      upload.append('file', videoFile)
      const uploadedVideo = await request('/upload/r2', { method: 'POST', body: upload }, state.adminToken)
      videoUrl = uploadedVideo.objectKey
      await request(`/admin/songs/${song.id}`, {
        method: 'PUT',
        body: JSON.stringify({ video_url: videoUrl }),
      }, state.adminToken)
      song.video_url = videoUrl
    }

    progress.textContent = 'Đang phân tích nhịp và kết xuất MP4…'
    const response = await fetch(`${API_BASE}/admin/songs/${song.id}/export`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${state.adminToken}`,
      },
      body: JSON.stringify({ bpm: bpmValue ? Number(bpmValue) : null, video_url: videoUrl }),
    })
    if (!response.ok) {
      const result = await response.json().catch(() => null)
      throw new Error(result?.error || `Không thể xuất MP4 (HTTP ${response.status}).`)
    }
    const blob = await response.blob()
    const objectUrl = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = `${song.title}.mp4`
    document.body.append(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(objectUrl)
    const bpm = response.headers.get('X-Audio-BPM')
    state.busy = false
    closeExportDialog()
    renderAdmin()
    notify(`Đã xuất MP4${bpm ? ` · ${bpm} BPM` : ''}.`)
  } catch (error) {
    state.busy = false
    submit.disabled = false
    progress.textContent = ''
    notify(error.message)
  }
}

function route() {
  if (isAdminRoute() && !isLocalAdminHost) {
    const publicUrl = location.pathname.startsWith('/admin-ui')
      ? `${location.origin}/`
      : `${location.pathname}${location.search}`
    window.history.replaceState(null, '', publicUrl)
    renderPublic()
    loadSongs().catch((error) => notify(error.message))
  } else if (isAdminRoute()) {
    renderAdmin()
    if (state.adminToken) loadAdminTab().catch(handleAdminLoadError)
    else openLocalAdminSession()
  } else {
    renderPublic()
    loadSongs().catch((error) => {
      const list = document.querySelector('#song-list')
      if (list) list.innerHTML = `<div class="error-state">Không thể kết nối máy chủ nhạc: ${escapeHtml(error.message)}</div>`
    })
  }
}

function isAdminRoute() {
  return location.hash.startsWith('#/admin')
    || (location.pathname.startsWith('/admin-ui') && !location.hash)
}

root.addEventListener('click', (event) => { handleClick(event) })
root.addEventListener('submit', (event) => { handleSubmit(event) })
root.addEventListener('change', (event) => {
  const videoInput = event.target.closest('#export-video-file')
  if (videoInput) {
    const preview = root.querySelector('#export-video-preview')
    const defaultPreview = root.querySelector('#export-default-preview')
    const videoField = root.querySelector('#export-video-field')
    const savedVideoNote = root.querySelector('#export-saved-video-note')
    if (state.exportPreviewUrl) URL.revokeObjectURL(state.exportPreviewUrl)
    state.exportPreviewUrl = videoInput.files[0] ? URL.createObjectURL(videoInput.files[0]) : ''
    const uploadMode = root.querySelector('input[name="background_mode"][value="upload"]')
    if (videoInput.files[0] && uploadMode) uploadMode.checked = true
    preview.hidden = !state.exportPreviewUrl
    preview.innerHTML = state.exportPreviewUrl
      ? `<video src="${state.exportPreviewUrl}" controls muted playsinline preload="metadata"></video>`
      : ''
    defaultPreview.hidden = Boolean(videoInput.files[0])
    videoField.hidden = root.querySelector('input[name="background_mode"]:checked')?.value !== 'upload'
    if (savedVideoNote) savedVideoNote.hidden = videoField.hidden || Boolean(videoInput.files[0])
    return
  }
  const backgroundMode = event.target.closest('input[name="background_mode"]')
  if (backgroundMode) {
    const upload = backgroundMode.value === 'upload'
    root.querySelector('#export-default-preview').hidden = upload
    root.querySelector('#export-video-field').hidden = !upload
    const preview = root.querySelector('#export-video-preview')
    preview.hidden = !upload || !state.exportPreviewUrl
    const savedVideoNote = root.querySelector('#export-saved-video-note')
    if (savedVideoNote) savedVideoNote.hidden = !upload || Boolean(state.exportPreviewUrl)
    return
  }
  const radio = event.target.closest('input[type="radio"][data-song-id]')
  if (!radio) return
  state.tiktokActions[radio.dataset.songId] = radio.value
  const executeButton = root.querySelector(`[data-action="tiktok-execute"][data-id="${radio.dataset.songId}"]`)
  if (executeButton) executeButton.disabled = state.busy || !radio.value
})
window.addEventListener('hashchange', route)
window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault()
  state.installPrompt = event
})
window.addEventListener('appinstalled', () => {
  state.installPrompt = null
  notify('Đã cài đặt KhanhMelody.')
})
route()
recordPublicVisit()
