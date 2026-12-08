import { render } from 'preact';
import { useState } from 'preact/hooks';
import { LeadForm } from './LeadForm.jsx';
import widgetStyles from './widget.css?inline';

const DEFAULT_PROXY_URL = import.meta.env.VITE_PROXY_URL || 'http://localhost:8787';
const DEFAULT_ENDPOINT = import.meta.env.VITE_PROXY_ENDPOINT || '/api/leads';

const DEFAULTS = {
  mode: 'inline', // 'inline' | 'floating'
  title: 'Đăng ký tư vấn doanh nghiệp',
  subtitle: 'Để lại thông tin doanh nghiệp, đội ngũ chuyên gia sẽ liên hệ hỗ trợ.',
  submitText: 'Gửi thông tin liên hệ',
  launcherText: 'Nhận tư vấn',
  accentColor: '#2563eb',
};

function WidgetApp({ config, onLeadSubmitted }) {
  const [isOpen, setIsOpen] = useState(false);

  const rootStyle = config.accentColor
    ? { '--lf-primary': config.accentColor }
    : undefined;

  if (config.mode === 'floating') {
    return (
      <div class="lf-root" style={rootStyle}>
        <div class="lf-floating-wrapper">
          {isOpen && (
            <div class="lf-floating-panel">
              <LeadForm
                proxyUrl={config.proxyUrl}
                endpoint={config.endpoint}
                title={config.title}
                subtitle={config.subtitle}
                submitText={config.submitText}
                onClose={() => setIsOpen(false)}
                onSuccess={onLeadSubmitted}
              />
            </div>
          )}

          <button
            type="button"
            class="lf-launcher-btn"
            onClick={() => setIsOpen((prev) => !prev)}
            aria-expanded={isOpen}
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
              aria-hidden="true"
            >
              {isOpen ? (
                <>
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </>
              ) : (
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              )}
            </svg>
            <span>{isOpen ? 'Đóng' : config.launcherText}</span>
          </button>
        </div>
      </div>
    );
  }

  return (
    <div class="lf-root" style={rootStyle}>
      <LeadForm
        proxyUrl={config.proxyUrl}
        endpoint={config.endpoint}
        title={config.title}
        subtitle={config.subtitle}
        submitText={config.submitText}
        onSuccess={onLeadSubmitted}
      />
    </div>
  );
}

const OBSERVED_ATTRS = [
  'proxy-url',
  'endpoint',
  'mode',
  'title',
  'subtitle',
  'submit-text',
  'launcher-text',
  'accent-color',
];

class LeadFlowWidgetElement extends HTMLElement {
  static get observedAttributes() {
    return OBSERVED_ATTRS;
  }

  constructor() {
    super();
    this._shadowRoot = this.attachShadow({ mode: 'open' });
    this._mountNode = null;
  }

  connectedCallback() {
    if (!this._mountNode) {
      const styleEl = document.createElement('style');
      styleEl.textContent = widgetStyles;

      this._mountNode = document.createElement('div');
      this._shadowRoot.appendChild(styleEl);
      this._shadowRoot.appendChild(this._mountNode);
    }
    this._render();
  }

  disconnectedCallback() {
    if (this._mountNode) {
      render(null, this._mountNode);
    }
  }

  attributeChangedCallback() {
    if (this._mountNode) {
      this._render();
    }
  }

  _getConfig() {
    return {
      proxyUrl: this.getAttribute('proxy-url') || DEFAULT_PROXY_URL,
      endpoint: this.getAttribute('endpoint') || DEFAULT_ENDPOINT,
      mode: this.getAttribute('mode') || DEFAULTS.mode,
      title: this.getAttribute('title') || DEFAULTS.title,
      subtitle: this.getAttribute('subtitle') ?? DEFAULTS.subtitle,
      submitText: this.getAttribute('submit-text') || DEFAULTS.submitText,
      launcherText: this.getAttribute('launcher-text') || DEFAULTS.launcherText,
      accentColor: this.getAttribute('accent-color') || DEFAULTS.accentColor,
    };
  }

  _render() {
    const config = this._getConfig();
    render(
      <WidgetApp
        config={config}
        onLeadSubmitted={(payload) => {
          this.dispatchEvent(
            new CustomEvent('leadflow:submitted', {
              detail: payload,
              bubbles: true,
              composed: true,
            })
          );
        }}
      />,
      this._mountNode
    );
  }
}

const TAG_NAME = 'leadflow-widget';

export function registerLeadFlowWidget() {
  if (typeof window === 'undefined' || !window.customElements) return;
  if (!window.customElements.get(TAG_NAME)) {
    window.customElements.define(TAG_NAME, LeadFlowWidgetElement);
  }
}

export function mountLeadFlowWidget(options = {}) {
  registerLeadFlowWidget();

  const el = document.createElement(TAG_NAME);
  const attrMap = {
    proxyUrl: 'proxy-url',
    endpoint: 'endpoint',
    mode: 'mode',
    title: 'title',
    subtitle: 'subtitle',
    submitText: 'submit-text',
    launcherText: 'launcher-text',
    accentColor: 'accent-color',
  };

  for (const [prop, attr] of Object.entries(attrMap)) {
    if (options[prop] !== undefined && options[prop] !== null) {
      el.setAttribute(attr, String(options[prop]));
    }
  }

  let container = document.body;
  if (typeof options.target === 'string') {
    container = document.querySelector(options.target) || document.body;
  } else if (options.target instanceof HTMLElement) {
    container = options.target;
  }

  container.appendChild(el);
  return el;
}

// Auto-register custom element on script load
registerLeadFlowWidget();

// Auto-mount if embedded via <script src=".../leadflow-widget.js" data-auto-mount ...>
// or with data-mode="floating" / data-target="#selector"
function autoMountFromScriptTag() {
  if (typeof document === 'undefined') return;
  const currentScript = document.currentScript;
  if (!currentScript) return;

  const ds = currentScript.dataset || {};
  const shouldAutoMount =
    ds.autoMount !== undefined ||
    ds.target !== undefined ||
    ds.mode === 'floating';

  if (!shouldAutoMount) return;

  const run = () => {
    mountLeadFlowWidget({
      target: ds.target,
      proxyUrl: ds.proxyUrl,
      endpoint: ds.endpoint,
      mode: ds.mode || (ds.target ? 'inline' : 'floating'),
      title: ds.title,
      subtitle: ds.subtitle,
      submitText: ds.submitText,
      launcherText: ds.launcherText,
      accentColor: ds.accentColor,
    });
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run, { once: true });
  } else {
    run();
  }
}

autoMountFromScriptTag();

if (typeof window !== 'undefined') {
  window.LeadFlowWidget = {
    mount: mountLeadFlowWidget,
    register: registerLeadFlowWidget,
  };
}
