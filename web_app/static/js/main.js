// 会议录音声纹识别系统 - JavaScript

document.addEventListener('DOMContentLoaded', function() {
    // 高亮当前导航
    highlightCurrentNav();

    // 简单的表单验证
    initFormValidation();
});

// 高亮当前导航
function highlightCurrentNav() {
    const path = window.location.pathname;
    const navMap = {
        '/voiceprint/list': 'nav-voiceprint-list',
        '/voiceprint/register': 'nav-voiceprint-register',
        '/meeting': 'nav-meeting-process',
        '/meeting/list': 'nav-meeting-list',
    };

    const activeNavId = navMap[path];
    if (activeNavId) {
        document.querySelectorAll('.nav-section a').forEach(link => {
            link.classList.remove('active');
        });
        const activeLink = document.getElementById(activeNavId);
        if (activeLink) {
            activeLink.classList.add('active');
        }
    }
}

// 表单验证
function initFormValidation() {
    const forms = document.querySelectorAll('form');
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            const requiredInputs = form.querySelectorAll('[required]');
            let isValid = true;

            requiredInputs.forEach(input => {
                if (!input.value.trim()) {
                    isValid = false;
                    input.style.borderColor = '#e53935';
                } else {
                    input.style.borderColor = '#ddd';
                }
            });

            if (!isValid && !form.classList.contains('login-form')) {
                e.preventDefault();
                alert('请填写所有必填项');
            }
        });
    });
}

// basename 过滤器（用于模板）
function basename(path) {
    if (!path) return '';
    return path.split('/').pop();
}

// 预留：网页录音功能
const AudioRecorder = {
    isRecording: false,
    mediaRecorder: null,
    audioChunks: [],

    async start() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            this.mediaRecorder = new MediaRecorder(stream);
            this.audioChunks = [];

            this.mediaRecorder.ondataavailable = (e) => {
                this.audioChunks.push(e.data);
            };

            this.mediaRecorder.onstop = () => {
                const audioBlob = new Blob(this.audioChunks, { type: 'audio/wav' });
                this.sendToServer(audioBlob);
            };

            this.mediaRecorder.start();
            this.isRecording = true;
            return true;
        } catch (err) {
            console.error('无法访问麦克风:', err);
            return false;
        }
    },

    stop() {
        if (this.mediaRecorder && this.isRecording) {
            this.mediaRecorder.stop();
            this.isRecording = false;
        }
    },

    sendToServer(blob) {
        // TODO: 实现上传到服务器
        console.log('音频数据已准备好，长度:', blob.size, 'bytes');
    }
};
