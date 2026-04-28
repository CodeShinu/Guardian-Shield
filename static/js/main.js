/**
 * Guardian Shield — JavaScript Principal
 * Interatividade da interface web
 */

'use strict';

// ============================================================
// UTILITÁRIOS
// ============================================================

const $ = (selector, ctx = document) => ctx.querySelector(selector);
const $$ = (selector, ctx = document) => [...ctx.querySelectorAll(selector)];

function debounce(fn, delay = 300) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), delay);
    };
}

function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function showNotification(message, type = 'info', duration = 4000) {
    const container = $('.flash-container') || createFlashContainer();
    const flash = document.createElement('div');
    flash.className = `flash flash-${type}`;

    const icons = { error: '❌', warning: '⚠️', success: '✅', info: 'ℹ️' };
    flash.innerHTML = `
        <span class="flash-icon">${icons[type] || 'ℹ️'}</span>
        <span class="flash-message">${message}</span>
        <button class="flash-close" onclick="this.parentElement.remove()">×</button>
    `;

    container.appendChild(flash);

    if (duration > 0) {
        setTimeout(() => flash.remove(), duration);
    }
}

function createFlashContainer() {
    const container = document.createElement('div');
    container.className = 'flash-container';
    document.querySelector('.main-content').prepend(container);
    return container;
}

// ============================================================
// CONTADOR DE CARACTERES
// ============================================================

function initCharCounters() {
    const counters = [
        { input: '#title',       counter: '#titleCount',  max: 200 },
        { input: '#description', counter: '#descCount',   max: 3000 },
    ];

    counters.forEach(({ input, counter, max }) => {
        const inputEl = $(input);
        const counterEl = $(counter);
        if (!inputEl || !counterEl) return;

        const update = () => {
            const len = inputEl.value.length;
            counterEl.textContent = len;
            counterEl.style.color = len > max * 0.9 ? '#dc3545' :
                                    len > max * 0.7 ? '#ffc107' : '#adb5bd';
        };

        inputEl.addEventListener('input', update);
        update();
    });
}

// ============================================================
// UPLOAD DE IMAGENS
// ============================================================

let selectedFiles = [];

function initImageUpload() {
    const uploadArea = $('#uploadArea');
    const fileInput = $('#images');
    const previewGrid = $('#imagePreview');

    if (!uploadArea || !fileInput) return;

    // Drag & Drop
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('drag-over');
    });

    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('drag-over');
    });

    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('drag-over');
        handleFiles(e.dataTransfer.files);
    });

    // File input change
    fileInput.addEventListener('change', (e) => {
        handleFiles(e.target.files);
    });

    function handleFiles(files) {
        const allowedTypes = ['image/png', 'image/jpeg', 'image/gif',
                              'image/webp', 'image/bmp'];
        const maxSize = 16 * 1024 * 1024; // 16MB total
        let totalSize = selectedFiles.reduce((sum, f) => sum + f.size, 0);

        Array.from(files).forEach(file => {
            if (!allowedTypes.includes(file.type)) {
                showNotification(`❌ Tipo não suportado: ${file.name}`, 'error');
                return;
            }

            if (totalSize + file.size > maxSize) {
                showNotification('❌ Tamanho total excede 16MB.', 'error');
                return;
            }

            if (selectedFiles.length >= 10) {
                showNotification('⚠️ Máximo de 10 imagens.', 'warning');
                return;
            }

            selectedFiles.push(file);
            totalSize += file.size;
            addPreview(file, selectedFiles.length - 1);
        });

        updateFileInput();
        updateUploadArea();
    }

    function addPreview(file, index) {
        if (!previewGrid) return;
        previewGrid.classList.remove('hidden');

        const reader = new FileReader();
        reader.onload = (e) => {
            const item = document.createElement('div');
            item.className = 'preview-item';
            item.dataset.index = index;
            item.innerHTML = `
                <img src="${e.target.result}" alt="${file.name}"
                     title="${file.name} (${formatFileSize(file.size)})">
                <button type="button" class="preview-remove"
                        onclick="removeImage(${index})" title="Remover">×</button>
            `;
            previewGrid.appendChild(item);
        };
        reader.readAsDataURL(file);
    }

    function updateUploadArea() {
        const countEl = uploadArea.querySelector('.upload-text');
        if (countEl && selectedFiles.length > 0) {
            const totalSize = selectedFiles.reduce((s, f) => s + f.size, 0);
            countEl.innerHTML = `
                <strong>${selectedFiles.length} imagem(ns) selecionada(s)</strong>
                (${formatFileSize(totalSize)}) —
                <label for="images" class="upload-link">adicionar mais</label>
            `;
        }
    }

    function updateFileInput() {
        // Cria novo DataTransfer para sincronizar com o input
        try {
            const dt = new DataTransfer();
            selectedFiles.forEach(f => dt.items.add(f));
            fileInput.files = dt.files;
        } catch (e) {
            // Fallback para browsers sem suporte a DataTransfer
            console.warn('DataTransfer não suportado:', e);
        }
    }

    // Expõe função de remoção globalmente
    window.removeImage = function(index) {
        selectedFiles.splice(index, 1);
        renderPreviews();
        updateFileInput();
        updateUploadArea();
    };

    function renderPreviews() {
        if (!previewGrid) return;
        previewGrid.innerHTML = '';

        if (selectedFiles.length === 0) {
            previewGrid.classList.add('hidden');
            const countEl = uploadArea.querySelector('.upload-text');
            if (countEl) {
                countEl.innerHTML = `
                    Arraste imagens aqui ou
                    <label for="images" class="upload-link">clique para selecionar</label>
                `;
            }
            return;
        }

        selectedFiles.forEach((file, idx) => addPreview(file, idx));
    }
}

// ============================================================
// SCRAPING DE URL
// ============================================================

function initScraper() {
    const btnScrape = $('#btnScrape');
    const urlInput = $('#url');
    const statusEl = $('#scrapeStatus');

    if (!btnScrape || !urlInput) return;

    btnScrape.addEventListener('click', async () => {
        const url = urlInput.value.trim();

        if (!url) {
            showNotification('⚠️ Informe uma URL para extrair dados.', 'warning');
            return;
        }

        if (!isValidUrl(url)) {
            showNotification('❌ URL inválida. Verifique o endereço.', 'error');
            return;
        }

        // UI de loading
        btnScrape.disabled = true;
        btnScrape.innerHTML = '<span class="spinner"></span> Extraindo...';
        showStatus('⏳ Extraindo dados do anúncio...', 'info');

        try {
            // Pré-preenche URL no form e submete para análise completa
            // O scraping real acontece no backend ao submeter o form
            showStatus(
                '✅ URL registrada! Clique em "Analisar Anúncio" para extrair e analisar.',
                'success'
            );
            showNotification(
                '✅ URL pronta. Preencha dados adicionais e clique em Analisar.',
                'success'
            );

        } catch (err) {
            showStatus(`❌ Erro: ${err.message}`, 'error');
        } finally {
            btnScrape.disabled = false;
            btnScrape.innerHTML = '🔍 Extrair Dados';
        }
    });

    // Detecta plataforma ao digitar URL
    urlInput.addEventListener('input', debounce(() => {
        const url = urlInput.value.trim();
        if (!url) {
            hideStatus();
            return;
        }

        const platform = detectPlatform(url);
        if (platform) {
            showStatus(`✅ Plataforma detectada: ${platform}`, 'success');
        } else if (url.length > 10) {
            showStatus('⚠️ Plataforma não reconhecida. Use análise manual.', 'warning');
        }
    }, 500));

    function showStatus(message, type) {
        if (!statusEl) return;
        statusEl.textContent = message;
        statusEl.className = `form-hint ${type === 'error' ? 'text-danger' :
                                          type === 'success' ? 'text-success' : ''}`;
        statusEl.classList.remove('hidden');
    }

    function hideStatus() {
        if (statusEl) statusEl.classList.add('hidden');
    }

    function isValidUrl(url) {
        try {
            new URL(url);
            return true;
        } catch {
            return false;
        }
    }

    function detectPlatform(url) {
        const platforms = {
            'olx.com.br': 'OLX',
            'mercadolivre.com.br': 'Mercado Livre',
            'facebook.com/marketplace': 'Facebook Marketplace (manual)',
        };

        for (const [domain, name] of Object.entries(platforms)) {
            if (url.includes(domain)) return name;
        }
        return null;
    }
}

// ============================================================
// FORMULÁRIO DE ANÁLISE
// ============================================================

function initAnalyzeForm() {
    const form = $('#analyzeForm');
    const btnAnalyze = $('#btnAnalyze');

    if (!form || !btnAnalyze) return;

    form.addEventListener('submit', (e) => {
        const title = $('#title')?.value.trim();
        const description = $('#description')?.value.trim();

        if (!title && !description) {
            e.preventDefault();
            showNotification(
                '❌ Informe pelo menos o título ou descrição do anúncio.',
                'error'
            );
            $('#title')?.focus();
            return;
        }

        // UI de loading
        const btnText = btnAnalyze.querySelector('.btn-text');
        const btnLoading = btnAnalyze.querySelector('.btn-loading');

        if (btnText) btnText.classList.add('hidden');
        if (btnLoading) {
            btnLoading.classList.remove('hidden');
            btnLoading.style.display = 'inline-flex';
        }

        btnAnalyze.disabled = true;

        // Timeout de segurança (60s)
        setTimeout(() => {
            if (btnAnalyze.disabled) {
                if (btnText) btnText.classList.remove('hidden');
                if (btnLoading) btnLoading.classList.add('hidden');
                btnAnalyze.disabled = false;
                showNotification(
                    '⚠️ A análise está demorando. Verifique sua conexão.',
                    'warning'
                );
            }
        }, 60000);
    });

    // Formatação automática de preço
    const priceInput = $('#price');
    if (priceInput) {
        priceInput.addEventListener('blur', () => {
            const val = priceInput.value.replace(/[^\d,\.]/g, '');
            if (val) {
                const num = parseFloat(val.replace(',', '.'));
                if (!isNaN(num)) {
                    priceInput.value = num.toFixed(2).replace('.', ',');
                }
            }
        });
    }

    // Formatação automática de telefone
    const phoneInput = $('#seller_phone');
    if (phoneInput) {
        phoneInput.addEventListener('input', () => {
            let val = phoneInput.value.replace(/\D/g, '');
            if (val.length <= 10) {
                val = val.replace(/(\d{2})(\d{4})(\d{0,4})/, '($1) $2-$3');
            } else {
                val = val.replace(/(\d{2})(\d{5})(\d{0,4})/, '($1) $2-$3');
            }
            phoneInput.value = val;
        });
    }
}

// ============================================================
// ANIMAÇÕES DE RESULTADO
// ============================================================

function initResultAnimations() {
    // Score circle animado
    const scoreCircle = $('.score-circle');
    if (scoreCircle) {
        const scoreNum = parseInt($('.score-number')?.textContent || '0');
        const color = getComputedStyle(scoreCircle)
            .getPropertyValue('--score-color').trim() || '#28a745';

        let current = 0;
        const target = scoreNum;
        const duration = 1200;
        const step = target / (duration / 16);

        const animate = () => {
            current = Math.min(current + step, target);
            const pct = (current / 100) * 360;

            scoreCircle.style.background =
                `conic-gradient(${color} ${pct}deg, #f1f3f5 ${pct}deg)`;

            if (current < target) requestAnimationFrame(animate);
        };

        setTimeout(animate, 300);
    }

    // Scroll suave para o resultado
    const resultHero = $('.result-hero');
    if (resultHero) {
        setTimeout(() => {
            resultHero.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 100);
    }
}

// ============================================================
// TOOLTIPS SIMPLES
// ============================================================

function initTooltips() {
    $$('[title]').forEach(el => {
        el.addEventListener('mouseenter', (e) => {
            const tooltip = document.createElement('div');
            tooltip.className = 'gs-tooltip';
            tooltip.textContent = el.title;
            tooltip.style.cssText = `
                position: fixed;
                background: #1a1a2e;
                color: white;
                padding: 6px 10px;
                border-radius: 6px;
                font-size: 12px;
                z-index: 9999;
                pointer-events: none;
                max-width: 250px;
                line-height: 1.4;
                box-shadow: 0 4px 12px rgba(0,0,0,0.2);
            `;
            document.body.appendChild(tooltip);

            const rect = el.getBoundingClientRect();
            tooltip.style.left = `${rect.left}px`;
            tooltip.style.top = `${rect.bottom + 6}px`;

            el._tooltip = tooltip;
        });

        el.addEventListener('mouseleave', () => {
            if (el._tooltip) {
                el._tooltip.remove();
                el._tooltip = null;
            }
        });
    });
}

// ============================================================
// COPY TO CLIPBOARD
// ============================================================

function initCopyButtons() {
    $$('[data-copy]').forEach(btn => {
        btn.addEventListener('click', async () => {
            const text = btn.dataset.copy;
            try {
                await navigator.clipboard.writeText(text);
                const original = btn.textContent;
                btn.textContent = '✅ Copiado!';
                setTimeout(() => { btn.textContent = original; }, 2000);
            } catch {
                showNotification('❌ Não foi possível copiar.', 'error');
            }
        });
    });
}

// ============================================================
// INICIALIZAÇÃO
// ============================================================

document.addEventListener('DOMContentLoaded', () => {
    initCharCounters();
    initImageUpload();
    initScraper();
    initAnalyzeForm();
    initResultAnimations();
    initTooltips();
    initCopyButtons();

    // Auto-fecha flash messages após 6s
    $$('.flash').forEach(flash => {
        setTimeout(() => {
            flash.style.transition = 'opacity 0.5s';
            flash.style.opacity = '0';
            setTimeout(() => flash.remove(), 500);
        }, 6000);
    });

    console.log('🛡️ Guardian Shield v1.0 — Interface carregada');
});