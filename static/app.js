(function () {
    const textInput = document.getElementById('text');
    const roomInput = document.getElementById('room');
    const sourceInput = document.getElementById('source');
    const satelliteInput = document.getElementById('satellite_id');
    const sendButton = document.getElementById('send');
    const loading = document.getElementById('loading');
    const errorBox = document.getElementById('error');
    const resultBox = document.getElementById('result');
    const summaryBox = document.getElementById('summary');
    const rawBox = document.getElementById('raw');

    function setLoading(show) {
        loading.classList.toggle('hidden', !show);
        sendButton.disabled = show;
    }

    function showError(message) {
        errorBox.textContent = message;
        errorBox.classList.remove('hidden');
        resultBox.classList.add('hidden');
    }

    function hideError() {
        errorBox.classList.add('hidden');
    }

    function renderSummary(data) {
        const items = [
            `<p><strong>ok:</strong> ${data.ok}</p>`,
            `<p><strong>request_id:</strong> ${data.request_id || '—'}</p>`,
            `<p><strong>reply:</strong> ${data.reply || '—'}</p>`,
            `<p><strong>need_confirm:</strong> ${data.need_confirm}</p>`,
        ];

        if (data.error) {
            items.push(`<p><strong>error:</strong> ${data.error}</p>`);
        }

        if (Array.isArray(data.actions) && data.actions.length > 0) {
            const actionRows = data.actions.map(function (action) {
                return `<li>${action.tool} → ${action.status}${action.target ? ' (' + action.target + ')' : ''}${action.message ? ': ' + action.message : ''}</li>`;
            }).join('');
            items.push(`<p><strong>actions:</strong></p><ul>${actionRows}</ul>`);
        }

        summaryBox.innerHTML = items.join('');
    }

    async function sendCommand() {
        const text = textInput.value.trim();
        if (!text) {
            showError('请输入指令');
            return;
        }

        hideError();
        setLoading(true);

        const payload = {
            text: text,
            source: sourceInput.value.trim() || 'web',
            satellite_id: satelliteInput.value.trim() || null,
            room: roomInput.value.trim() || null,
        };

        try {
            const response = await fetch('/api/command', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload),
            });

            let data;
            try {
                data = await response.json();
            } catch (parseError) {
                const body = await response.text();
                showError(`响应解析失败: ${response.status} ${body.slice(0, 200)}`);
                return;
            }

            if (!response.ok) {
                showError(`请求失败: ${response.status} ${data.detail || data.error || ''}`);
                return;
            }

            renderSummary(data);
            rawBox.textContent = JSON.stringify(data, null, 2);
            resultBox.classList.remove('hidden');
        } catch (networkError) {
            showError(`网络错误: ${networkError.message}`);
        } finally {
            setLoading(false);
        }
    }

    sendButton.addEventListener('click', sendCommand);
    textInput.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') {
            sendCommand();
        }
    });

    document.querySelectorAll('.example').forEach(function (button) {
        button.addEventListener('click', function () {
            textInput.value = button.dataset.text;
            sendCommand();
        });
    });
})();
