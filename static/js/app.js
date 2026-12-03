/* =============================================================
   StudyBud — interface behaviour
   Progressive enhancement: every page works without this file.
   ============================================================= */
(function () {
  'use strict';

  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => Array.from(scope.querySelectorAll(selector));
  const csrfToken = $('meta[name="csrf-token"]')?.content || '';

  document.documentElement.classList.add('js');

  /* ── Top bar shadow on scroll ─────────────────────────────── */
  const topbar = $('#topbar');
  if (topbar) {
    const onScroll = () => topbar.classList.toggle('is-scrolled', window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  /* ── User menu ────────────────────────────────────────────── */
  const usermenu = $('#usermenu');
  const usermenuToggle = $('#usermenu-toggle');
  const usermenuPanel = $('#usermenu-panel');

  if (usermenu && usermenuToggle && usermenuPanel) {
    const closeMenu = () => {
      usermenuPanel.hidden = true;
      usermenuToggle.setAttribute('aria-expanded', 'false');
    };

    usermenuToggle.addEventListener('click', (event) => {
      event.stopPropagation();
      const willOpen = usermenuPanel.hidden;
      usermenuPanel.hidden = !willOpen;
      usermenuToggle.setAttribute('aria-expanded', String(willOpen));
    });

    document.addEventListener('click', (event) => {
      if (!usermenu.contains(event.target)) closeMenu();
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeMenu();
    });
  }

  /* ── Mobile navigation ────────────────────────────────────── */
  const mobileToggle = $('#mobile-toggle');
  const mobileNav = $('#mobile-nav');

  if (mobileToggle && mobileNav) {
    const icon = mobileToggle.querySelector('use');

    const setMobileNav = (open) => {
      mobileNav.hidden = !open;
      mobileToggle.setAttribute('aria-expanded', String(open));
      mobileToggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      if (icon) icon.setAttribute('href', open ? '#i-x' : '#i-menu');
    };

    mobileToggle.addEventListener('click', () => setMobileNav(mobileNav.hidden));

    $$('a', mobileNav).forEach((link) => link.addEventListener('click', () => setMobileNav(false)));

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !mobileNav.hidden) setMobileNav(false);
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 900 && !mobileNav.hidden) setMobileNav(false);
    });
  }

  /* ── Flash messages ───────────────────────────────────────── */
  $$('.alert').forEach((alert) => {
    const dismiss = () => {
      alert.style.transition = 'opacity 160ms ease, transform 160ms ease';
      alert.style.opacity = '0';
      alert.style.transform = 'translateY(-4px)';
      window.setTimeout(() => alert.remove(), 170);
    };

    $('.alert__close', alert)?.addEventListener('click', dismiss);
    window.setTimeout(dismiss, 7000);
  });

  /* ── Password visibility ──────────────────────────────────── */
  $$('.js-toggle-password').forEach((button) => {
    button.addEventListener('click', () => {
      const input = button.parentElement.querySelector('input');
      if (!input) return;

      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');

      const icon = button.querySelector('use');
      if (icon) icon.setAttribute('href', show ? '#i-eye-off' : '#i-eye');
    });
  });

  /* ── Tabs ─────────────────────────────────────────────────── */
  const tabs = $$('.tab[data-tab]');
  if (tabs.length) {
    const activate = (name) => {
      tabs.forEach((tab) => {
        const active = tab.dataset.tab === name;
        tab.classList.toggle('is-active', active);
        tab.setAttribute('aria-selected', String(active));
      });

      $$('.tab-panel[data-panel]').forEach((panel) => {
        panel.hidden = panel.dataset.panel !== name;
      });
    };

    tabs.forEach((tab) => {
      tab.addEventListener('click', () => activate(tab.dataset.tab));
    });
  }

  /* ── Inline reply forms ───────────────────────────────────── */
  const closeAllReplyForms = (except) => {
    $$('.reply-form').forEach((form) => {
      if (form !== except) form.hidden = true;
    });
  };

  $$('.reply-btn').forEach((button) => {
    button.addEventListener('click', () => {
      const form = document.getElementById('reply-form-' + button.dataset.id);
      if (!form) return;

      const willOpen = form.hidden;
      closeAllReplyForms(form);
      form.hidden = !willOpen;

      if (willOpen) {
        const input = $('input[name="body"]', form);
        input?.focus();
        form.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    });
  });

  $$('.cancel-reply-btn').forEach((button) => {
    button.addEventListener('click', () => {
      const form = document.getElementById('reply-form-' + button.dataset.id);
      if (form) form.hidden = true;
    });
  });

  /* ── Toast helper ─────────────────────────────────────────── */
  function toast(message) {
    let stack = $('.toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'toast-stack';
      document.body.appendChild(stack);
    }

    const item = document.createElement('div');
    item.className = 'toast';
    item.setAttribute('role', 'status');

    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    icon.setAttribute('class', 'icon');
    const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    use.setAttribute('href', '#i-check');
    icon.appendChild(use);

    const text = document.createElement('span');
    text.textContent = message;

    item.append(icon, text);
    stack.appendChild(item);

    window.setTimeout(() => {
      item.style.opacity = '0';
      item.style.transform = 'translateY(6px)';
      window.setTimeout(() => item.remove(), 180);
    }, 2200);
  }

  /* ── Copy room link ───────────────────────────────────────── */
  const copyLink = $('#copy-link');
  if (copyLink) {
    copyLink.addEventListener('click', async () => {
      const url = copyLink.dataset.url || window.location.href;

      try {
        await navigator.clipboard.writeText(url);
        toast('Link copied to clipboard');
      } catch (error) {
        const helper = document.createElement('textarea');
        helper.value = url;
        helper.style.position = 'fixed';
        helper.style.opacity = '0';
        document.body.appendChild(helper);
        helper.select();
        document.execCommand('copy');
        helper.remove();
        toast('Link copied to clipboard');
      }
    });
  }

  /* ── AI study assistant ───────────────────────────────────── */
  const aiToggle = $('#ai-toggle-btn');
  const aiWindow = $('#ai-chat-window');
  const aiClose = $('#ai-close-btn');
  const aiForm = $('#ai-chat-form');
  const aiInput = $('#ai-input');
  const aiMessages = $('#ai-messages');

  if (aiToggle && aiWindow && aiForm && aiInput && aiMessages) {
    const context = $('#ai-context');
    const roomName = context?.dataset.room || 'General Study';
    const topicName = context?.dataset.topic || 'General';

    const setChatOpen = (open) => {
      aiWindow.hidden = !open;
      aiToggle.setAttribute('aria-expanded', String(open));
      if (open) aiInput.focus();
    };

    aiToggle.addEventListener('click', () => setChatOpen(aiWindow.hidden));
    aiClose?.addEventListener('click', () => setChatOpen(false));

    const escapeHtml = (text) =>
      text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

    const appendMessage = (text, kind) => {
      const bubble = document.createElement('div');
      bubble.className = 'ai-msg ai-msg--' + kind;
      bubble.innerHTML = escapeHtml(text).replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
      aiMessages.appendChild(bubble);
      aiMessages.scrollTop = aiMessages.scrollHeight;
      return bubble;
    };

    aiForm.addEventListener('submit', async (event) => {
      event.preventDefault();

      const text = aiInput.value.trim();
      if (!text) return;

      appendMessage(text, 'user');
      aiInput.value = '';

      const pending = appendMessage('Thinking…', 'bot');
      pending.classList.add('is-pending');

      try {
        const response = await fetch('/api/ai-chat/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken,
            'Accept': 'application/json',
          },
          body: JSON.stringify({
            query: text,
            room_name: roomName,
            topic_name: topicName,
          }),
        });

        let data = {};
        try { data = await response.json(); } catch (error) { /* empty body */ }

        if (response.status === 401 || response.status === 403) {
          pending.remove();
          appendMessage('Please log in to use the AI study assistant.', 'error');
          return;
        }
        if (response.status === 429) {
          pending.remove();
          appendMessage('You are asking too quickly. Give it a moment and try again.', 'error');
          return;
        }
        if (!response.ok) {
          throw new Error(data.detail || data.error || 'AI request rejected');
        }

        let payload = data;
        if (payload.status !== 'SUCCESS') {
          const statusUrl = payload.status_url;
          if (!statusUrl) throw new Error('AI request did not start');
          const started = Date.now();
          while (Date.now() - started < 90000) {
            await new Promise((resolve) => setTimeout(resolve, 900));
            const statusResponse = await fetch(statusUrl, {
              headers: { 'Accept': 'application/json' },
              cache: 'no-store',
            });
            if (!statusResponse.ok) throw new Error('AI job not found');
            payload = await statusResponse.json();
            if (payload.status === 'SUCCESS') break;
            if (payload.status === 'FAILURE') {
              throw new Error(payload.error || 'AI job failed');
            }
          }
          if (payload.status !== 'SUCCESS') {
            throw new Error('AI job timed out');
          }
        }

        pending.remove();
        const answer = payload.result && payload.result.response;
        if (answer) {
          appendMessage(answer, 'bot');
        } else {
          appendMessage('The AI assistant is unavailable right now. Please try again in a moment.', 'error');
        }
      } catch (error) {
        pending.remove();
        console.error('AI assistant error:', error);
        appendMessage('Could not reach the AI service. Check your connection and try again.', 'error');
      }
    });
  }

  /* ── Textarea auto-grow ───────────────────────────────────── */
  $$('textarea').forEach((textarea) => {
    const grow = () => {
      textarea.style.height = 'auto';
      textarea.style.height = Math.min(textarea.scrollHeight, 320) + 'px';
    };
    textarea.addEventListener('input', grow);
    if (textarea.value) grow();
  });
})();
