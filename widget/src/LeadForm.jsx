import { useState } from 'preact/hooks';

const COMPANY_SIZES = [
  { value: '', label: 'Chọn quy mô nhân sự...' },
  { value: '1-20', label: '1 - 20 nhân sự' },
  { value: '21-50', label: '21 - 50 nhân sự' },
  { value: '51-200', label: '51 - 200 nhân sự' },
  { value: '201-500', label: '201 - 500 nhân sự' },
  { value: '500+', label: 'Trên 500 nhân sự' },
];

const INITIAL_FORM = {
  companyName: '',
  companyWebsite: '',
  companySize: '',
  contactName: '',
  jobTitle: '',
  email: '',
  phone: '',
  message: '',
  websiteHp: '', // honeypot anti-spam field
};

function buildEndpointUrl(proxyUrl, endpoint) {
  const base = (proxyUrl || '').trim().replace(/\/+$/, '');
  const path = (endpoint || '/api/leads').trim();
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

function normalizeWebsite(raw) {
  const value = raw.trim();
  if (!value) return '';
  if (/^https?:\/\//i.test(value)) return value;
  return `https://${value}`;
}

function validateForm(values) {
  const errors = {};

  if (!values.companyName.trim()) {
    errors.companyName = 'Vui lòng nhập tên doanh nghiệp.';
  }

  if (values.companyWebsite.trim()) {
    try {
      const parsed = new URL(normalizeWebsite(values.companyWebsite));
      if (!parsed.hostname.includes('.')) {
        errors.companyWebsite = 'Website không hợp lệ (VD: company.com).';
      }
    } catch {
      errors.companyWebsite = 'Website không hợp lệ (VD: company.com).';
    }
  }

  if (!values.contactName.trim()) {
    errors.contactName = 'Vui lòng nhập họ và tên người liên hệ.';
  }

  const email = values.email.trim();
  if (!email) {
    errors.email = 'Vui lòng nhập email công việc.';
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    errors.email = 'Địa chỉ email không đúng định dạng.';
  }

  const phone = values.phone.trim();
  if (!phone) {
    errors.phone = 'Vui lòng nhập số điện thoại.';
  } else if (!/^[+\d][\d\s().-]{7,18}$/.test(phone)) {
    errors.phone = 'Số điện thoại không hợp lệ.';
  }

  return errors;
}

export function LeadForm({
  proxyUrl,
  endpoint,
  title,
  subtitle,
  submitText,
  onClose,
  onSuccess,
}) {
  const [values, setValues] = useState(INITIAL_FORM);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState('idle'); // idle | submitting | success | error
  const [serverError, setServerError] = useState('');

  const handleChange = (field) => (event) => {
    const nextValue = event.currentTarget.value;
    setValues((prev) => ({ ...prev, [field]: nextValue }));
    if (errors[field]) {
      setErrors((prev) => {
        const copy = { ...prev };
        delete copy[field];
        return copy;
      });
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setServerError('');

    // Silently ignore obvious bot submissions
    if (values.websiteHp) {
      setStatus('success');
      return;
    }

    const validationErrors = validateForm(values);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    if (!proxyUrl) {
      setStatus('error');
      setServerError(
        'Chưa cấu hình proxy URL (VITE_PROXY_URL hoặc thuộc tính proxy-url).'
      );
      return;
    }

    const payload = {
      company: {
        name: values.companyName.trim(),
        website: normalizeWebsite(values.companyWebsite),
        size: values.companySize,
      },
      contact: {
        name: values.contactName.trim(),
        jobTitle: values.jobTitle.trim(),
        email: values.email.trim(),
        phone: values.phone.trim(),
      },
      message: values.message.trim(),
      metadata: {
        pageUrl: typeof window !== 'undefined' ? window.location.href : '',
        pageTitle: typeof document !== 'undefined' ? document.title : '',
        referrer: typeof document !== 'undefined' ? document.referrer : '',
        submittedAt: new Date().toISOString(),
      },
    };

    const targetUrl = buildEndpointUrl(proxyUrl, endpoint);
    setStatus('submitting');

    try {
      const response = await fetch(targetUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        let detail = `Máy chủ trả về mã lỗi ${response.status}.`;
        try {
          const data = await response.json();
          if (data?.error) detail = data.error;
        } catch {
          // ignore non-JSON error body
        }
        throw new Error(detail);
      }

      setStatus('success');
      if (typeof onSuccess === 'function') {
        onSuccess(payload);
      }
    } catch (err) {
      setStatus('error');
      setServerError(
        err instanceof Error && err.message
          ? `Không thể gửi thông tin: ${err.message}`
          : 'Không thể kết nối đến máy chủ. Vui lòng thử lại sau.'
      );
    }
  };

  const handleReset = () => {
    setValues(INITIAL_FORM);
    setErrors({});
    setServerError('');
    setStatus('idle');
  };

  return (
    <div class="lf-card">
      <div class="lf-header">
        <div>
          <h2 class="lf-title">{title}</h2>
          {subtitle && <p class="lf-subtitle">{subtitle}</p>}
        </div>
        {onClose && (
          <button
            type="button"
            class="lf-close-btn"
            aria-label="Đóng biểu mẫu"
            onClick={onClose}
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        )}
      </div>

      {status === 'success' ? (
        <div class="lf-success-box" role="status">
          <div class="lf-success-icon" aria-hidden="true">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="20 6 9 17 4 12" />
            </svg>
          </div>
          <h3 class="lf-success-title">Cảm ơn doanh nghiệp của bạn!</h3>
          <p class="lf-success-desc">
            Chúng tôi đã nhận được thông tin liên hệ và sẽ phản hồi trong thời
            gian sớm nhất.
          </p>
          <button type="button" class="lf-secondary-btn" onClick={handleReset}>
            Gửi yêu cầu khác
          </button>
        </div>
      ) : (
        <form class="lf-form" onSubmit={handleSubmit} noValidate>
          {/* Honeypot field */}
          <input
            type="text"
            tabIndex={-1}
            autoComplete="off"
            class="lf-honeypot"
            value={values.websiteHp}
            onInput={handleChange('websiteHp')}
            aria-hidden="true"
          />

          {status === 'error' && serverError && (
            <div class="lf-alert lf-alert-error" role="alert">
              {serverError}
            </div>
          )}

          <div class="lf-grid">
            <div class="lf-field">
              <label class="lf-label" for="lf-company-name">
                Tên doanh nghiệp <span class="lf-required">*</span>
              </label>
              <input
                id="lf-company-name"
                type="text"
                class={`lf-input ${errors.companyName ? 'lf-invalid' : ''}`}
                placeholder="VD: Công ty TNHH ABC"
                value={values.companyName}
                onInput={handleChange('companyName')}
                required
              />
              {errors.companyName && (
                <span class="lf-error-text">{errors.companyName}</span>
              )}
            </div>

            <div class="lf-field">
              <label class="lf-label" for="lf-company-website">
                Website doanh nghiệp
              </label>
              <input
                id="lf-company-website"
                type="url"
                class={`lf-input ${errors.companyWebsite ? 'lf-invalid' : ''}`}
                placeholder="https://company.com"
                value={values.companyWebsite}
                onInput={handleChange('companyWebsite')}
              />
              {errors.companyWebsite && (
                <span class="lf-error-text">{errors.companyWebsite}</span>
              )}
            </div>
          </div>

          <div class="lf-grid">
            <div class="lf-field">
              <label class="lf-label" for="lf-contact-name">
                Họ và tên <span class="lf-required">*</span>
              </label>
              <input
                id="lf-contact-name"
                type="text"
                class={`lf-input ${errors.contactName ? 'lf-invalid' : ''}`}
                placeholder="Nguyễn Văn A"
                value={values.contactName}
                onInput={handleChange('contactName')}
                required
              />
              {errors.contactName && (
                <span class="lf-error-text">{errors.contactName}</span>
              )}
            </div>

            <div class="lf-field">
              <label class="lf-label" for="lf-job-title">
                Chức vụ / Vai trò
              </label>
              <input
                id="lf-job-title"
                type="text"
                class="lf-input"
                placeholder="VD: Giám đốc kinh doanh"
                value={values.jobTitle}
                onInput={handleChange('jobTitle')}
              />
            </div>
          </div>

          <div class="lf-grid">
            <div class="lf-field">
              <label class="lf-label" for="lf-email">
                Email công việc <span class="lf-required">*</span>
              </label>
              <input
                id="lf-email"
                type="email"
                class={`lf-input ${errors.email ? 'lf-invalid' : ''}`}
                placeholder="name@company.com"
                value={values.email}
                onInput={handleChange('email')}
                required
              />
              {errors.email && (
                <span class="lf-error-text">{errors.email}</span>
              )}
            </div>

            <div class="lf-field">
              <label class="lf-label" for="lf-phone">
                Số điện thoại <span class="lf-required">*</span>
              </label>
              <input
                id="lf-phone"
                type="tel"
                class={`lf-input ${errors.phone ? 'lf-invalid' : ''}`}
                placeholder="0912 345 678"
                value={values.phone}
                onInput={handleChange('phone')}
                required
              />
              {errors.phone && (
                <span class="lf-error-text">{errors.phone}</span>
              )}
            </div>
          </div>

          <div class="lf-field">
            <label class="lf-label" for="lf-company-size">
              Quy mô doanh nghiệp
            </label>
            <select
              id="lf-company-size"
              class="lf-select"
              value={values.companySize}
              onChange={handleChange('companySize')}
            >
              {COMPANY_SIZES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>

          <div class="lf-field">
            <label class="lf-label" for="lf-message">
              Nhu cầu tư vấn
            </label>
            <textarea
              id="lf-message"
              class="lf-textarea"
              placeholder="Mô tả ngắn gọn nhu cầu hoặc mục tiêu của doanh nghiệp bạn..."
              value={values.message}
              onInput={handleChange('message')}
            />
          </div>

          <button
            type="submit"
            class="lf-submit-btn"
            disabled={status === 'submitting'}
          >
            {status === 'submitting' ? (
              <>
                <span class="lf-spinner" aria-hidden="true" />
                Đang gửi thông tin...
              </>
            ) : (
              submitText
            )}
          </button>

          <p class="lf-footer-note">
            Thông tin doanh nghiệp của bạn được bảo mật tuyệt đối.
          </p>
        </form>
      )}
    </div>
  );
}
