// ══ Panel flip ══
const container   = document.getElementById('container');
const registerBtn = document.getElementById('register');
const loginBtn    = document.getElementById('login');
registerBtn.addEventListener('click', () => container.classList.add('active'));
loginBtn.addEventListener('click',    () => container.classList.remove('active'));

// ══ Role toggle – smooth slider ══
document.querySelectorAll('.role-toggle').forEach(group => {
    group.querySelectorAll('.role-btn').forEach((btn, idx) => {
        btn.addEventListener('click', () => {
            group.querySelectorAll('.role-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            idx === 1 ? group.classList.add('admin-active') : group.classList.remove('admin-active');
        });
    });
});

// ══ Password visibility ══
function togglePassword(inputId, btn) {
    const input = document.getElementById(inputId);
    const icon  = btn.querySelector('i');
    if (input.type === 'password') {
        input.type = 'text';
        icon.classList.replace('fa-eye', 'fa-eye-slash');
    } else {
        input.type = 'password';
        icon.classList.replace('fa-eye-slash', 'fa-eye');
    }
}

// ══ Animated background canvas (body) ══
(function () {
    const canvas = document.getElementById('bg-canvas');
    const ctx    = canvas.getContext('2d');
    function resize() { canvas.width = window.innerWidth; canvas.height = window.innerHeight; }
    resize();
    window.addEventListener('resize', resize);

    const COLORS = ['#329D9C','#2ECC71','#1A3C6E','#56C596','#7BE495'];
    const nodes  = Array.from({ length: 30 }, () => ({
        x: Math.random() * window.innerWidth,
        y: Math.random() * window.innerHeight,
        r: 2.5 + Math.random() * 4,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        color: COLORS[Math.floor(Math.random() * COLORS.length)],
        alpha: 0.12 + Math.random() * 0.2,
    }));

    function draw() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        for (let i = 0; i < nodes.length; i++) {
            for (let j = i + 1; j < nodes.length; j++) {
                const dx = nodes[i].x - nodes[j].x, dy = nodes[i].y - nodes[j].y;
                const d  = Math.sqrt(dx*dx + dy*dy);
                if (d < 170) {
                    ctx.beginPath();
                    ctx.strokeStyle = `rgba(50,157,156,${0.06 * (1 - d/170)})`;
                    ctx.lineWidth = 1;
                    ctx.moveTo(nodes[i].x, nodes[i].y);
                    ctx.lineTo(nodes[j].x, nodes[j].y);
                    ctx.stroke();
                }
            }
        }
        nodes.forEach(n => {
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
            const hex = Math.round(n.alpha * 255).toString(16).padStart(2,'0');
            ctx.fillStyle = n.color + hex;
            ctx.fill();
            n.x += n.vx; n.y += n.vy;
            if (n.x < 0 || n.x > canvas.width)  n.vx *= -1;
            if (n.y < 0 || n.y > canvas.height)  n.vy *= -1;
        });
        requestAnimationFrame(draw);
    }
    draw();
})();

// ══ Animated canvas INSIDE the toggle panel ══
(function () {
    // We use ONE canvas covering the full .toggle div width
    const toggle = document.querySelector('.toggle');
    const canvas = document.createElement('canvas');
    canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:0;';
    toggle.prepend(canvas);

    function resize() {
        const r = toggle.getBoundingClientRect();
        canvas.width  = r.width  || 840;
        canvas.height = r.height || 530;
    }
    resize();
    window.addEventListener('resize', resize);

    const ctx = canvas.getContext('2d');
    const PTS = Array.from({ length: 22 }, () => ({
        x:  Math.random() * (canvas.width  || 840),
        y:  Math.random() * (canvas.height || 530),
        r:  2 + Math.random() * 3.5,
        vx: (Math.random() - 0.5) * 0.5,
        vy: (Math.random() - 0.5) * 0.5,
    }));

    function drawPanel() {
        const w = canvas.width, h = canvas.height;
        ctx.clearRect(0, 0, w, h);

        // Lines
        for (let i = 0; i < PTS.length; i++) {
            for (let j = i + 1; j < PTS.length; j++) {
                const dx = PTS[i].x - PTS[j].x, dy = PTS[i].y - PTS[j].y;
                const d  = Math.sqrt(dx*dx + dy*dy);
                if (d < 140) {
                    ctx.beginPath();
                    ctx.strokeStyle = `rgba(255,255,255,${0.12 * (1 - d/140)})`;
                    ctx.lineWidth = 0.8;
                    ctx.moveTo(PTS[i].x, PTS[i].y);
                    ctx.lineTo(PTS[j].x, PTS[j].y);
                    ctx.stroke();
                }
            }
        }
        // Dots
        PTS.forEach(p => {
            ctx.beginPath();
            ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(255,255,255,0.22)';
            ctx.fill();
            p.x += p.vx; p.y += p.vy;
            if (p.x < 0 || p.x > w) p.vx *= -1;
            if (p.y < 0 || p.y > h) p.vy *= -1;
        });
        requestAnimationFrame(drawPanel);
    }
    drawPanel();
})();
