document.addEventListener('DOMContentLoaded', function() {
    const markReadBtns = document.querySelectorAll('.mark-read-btn');
    markReadBtns.forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            const notifId = this.dataset.notifId;
            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]');
            if (!csrfToken) {
                const cookies = document.cookie.split(';');
                let token = '';
                cookies.forEach(function(c) {
                    if (c.trim().startsWith('csrftoken=')) {
                        token = c.trim().split('=')[1];
                    }
                });
                fetch('/notifications/' + notifId + '/read/', {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': token,
                    },
                }).then(function(r) {
                    if (r.ok) {
                        const item = btn.closest('.notification-item');
                        if (item) {
                            item.classList.remove('unread');
                        }
                        btn.remove();
                        if (!document.querySelector('.notification-item.unread')) {
                            var badge = document.querySelector('.nav-badge');
                            if (badge) badge.remove();
                        }
                    }
                });
            } else {
                fetch('/notifications/' + notifId + '/read/', {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken.value,
                    },
                }).then(function(r) {
                    if (r.ok) {
                        const item = btn.closest('.notification-item');
                        if (item) {
                            item.classList.remove('unread');
                        }
                        btn.remove();
                        if (!document.querySelector('.notification-item.unread')) {
                            var badge = document.querySelector('.nav-badge');
                            if (badge) badge.remove();
                        }
                    }
                });
            }
        });
    });

    const markAllBtn = document.getElementById('mark-all-read');
    if (markAllBtn) {
        markAllBtn.addEventListener('click', function(e) {
            e.preventDefault();
            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]');
            let token = '';
            if (csrfToken) {
                token = csrfToken.value;
            } else {
                const cookies = document.cookie.split(';');
                cookies.forEach(function(c) {
                    if (c.trim().startsWith('csrftoken=')) {
                        token = c.trim().split('=')[1];
                    }
                });
            }
            fetch('/notifications/mark-all-read/', {
                method: 'POST',
                headers: { 'X-CSRFToken': token },
            }).then(function(r) {
                if (r.ok) {
                    document.querySelectorAll('.notification-item.unread').forEach(function(item) {
                        item.classList.remove('unread');
                        var readBtn = item.querySelector('.mark-read-btn');
                        if (readBtn) readBtn.remove();
                    });
                    var badge = document.querySelector('.nav-badge');
                    if (badge) badge.remove();
                }
            });
        });
    }

    const searchInput = document.getElementById('game-search');
    if (searchInput) {
        let debounceTimer;
        searchInput.addEventListener('input', function() {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(function() {
                const query = searchInput.value.trim();
                if (query.length >= 2) {
                    window.location.href = '/search/?q=' + encodeURIComponent(query);
                }
            }, 500);
        });
    }

    const rangeSlider = document.getElementById('discount-range');
    const rangeValue = document.getElementById('discount-value');
    if (rangeSlider && rangeValue) {
        rangeSlider.addEventListener('input', function() {
            rangeValue.textContent = this.value + '%';
        });
    }

    function getCsrfToken() {
        var el = document.querySelector('[name=csrfmiddlewaretoken]');
        if (el) return el.value;
        var cookies = document.cookie.split(';');
        for (var i = 0; i < cookies.length; i++) {
            var c = cookies[i].trim();
            if (c.startsWith('csrftoken=')) return c.split('=')[1];
        }
        return '';
    }

    document.querySelectorAll('.save-deal-btn').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            var wrap = this.closest('.save-deal-wrap');
            wrap.classList.toggle('open');
        });
    });

    document.querySelectorAll('.save-option').forEach(function(opt) {
        opt.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            var wrap = this.closest('.save-deal-wrap');
            var btn = wrap.querySelector('.save-deal-btn');
            var gameId = btn.dataset.gameId;
            var minutes = parseInt(this.dataset.minutes);

            var fd = new FormData();
            fd.append('game_id', gameId);
            fd.append('notify_minutes', minutes);
            fetch('/api/toggle-save/', {
                method: 'POST',
                body: fd,
                headers: {'X-CSRFToken': getCsrfToken()}
            }).then(function(r) { return r.json(); }).then(function(data) {
                wrap.classList.remove('open');
                if (data.status === 'saved') {
                    btn.classList.add('saved');
                    btn.innerHTML = '&#9733;';
                } else if (data.status === 'removed') {
                    btn.classList.remove('saved');
                    btn.innerHTML = '&#9734;';
                } else if (data.status === 'updated') {
                    btn.classList.add('saved');
                    btn.innerHTML = '&#9733;';
                }
            });
        });
    });

    document.addEventListener('click', function(e) {
        document.querySelectorAll('.save-deal-wrap.open').forEach(function(wrap) {
            if (!wrap.contains(e.target)) wrap.classList.remove('open');
        });
    });
});
