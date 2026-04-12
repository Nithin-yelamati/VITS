(function () {
    function ready(callback) {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", callback);
        } else {
            callback();
        }
    }

    function savePreference(key, value) {
        localStorage.setItem("ux." + key, value);
    }

    function getPreference(key, fallback) {
        return localStorage.getItem("ux." + key) || fallback;
    }

    function normalizeTheme(theme) {
        if (theme === "dark") {
            return "dark";
        }
        return "light";
    }

    function updateThemeControls(theme) {
        const themeSelect = document.querySelector("[data-pref-theme]");
        const themeToggle = document.querySelector("[data-theme-toggle]");
        if (themeSelect) {
            themeSelect.value = theme;
        }
        if (themeToggle) {
            themeToggle.innerText = theme === "dark" ? "Light Mode" : "Dark Mode";
        }
    }

    function setTheme(theme) {
        const normalized = normalizeTheme(theme);
        document.body.dataset.theme = normalized;
        savePreference("theme", normalized);
        updateThemeControls(normalized);
    }

    function applyPreferences() {
        const theme = normalizeTheme(getPreference("theme", "light"));
        const density = getPreference("density", "comfortable");
        document.body.dataset.theme = theme;
        document.body.dataset.density = density;

        const themeSelect = document.querySelector("[data-pref-theme]");
        const densitySelect = document.querySelector("[data-pref-density]");
        const pageSizeSelect = document.querySelector("[data-pref-page-size]");
        if (themeSelect) {
            themeSelect.value = theme;
            themeSelect.addEventListener("change", function () {
                setTheme(themeSelect.value);
            });
        }

        const themeToggle = document.querySelector("[data-theme-toggle]");
        if (themeToggle) {
            themeToggle.addEventListener("click", function () {
                const activeTheme = normalizeTheme(document.body.dataset.theme);
                const nextTheme = activeTheme === "dark" ? "light" : "dark";
                setTheme(nextTheme);
            });
        }

        updateThemeControls(theme);
        if (densitySelect) {
            densitySelect.value = density;
            densitySelect.addEventListener("change", function () {
                savePreference("density", densitySelect.value);
                document.body.dataset.density = densitySelect.value;
            });
        }
        if (pageSizeSelect) {
            const saved = getPreference("pageSize", "10");
            pageSizeSelect.value = saved;
            pageSizeSelect.addEventListener("change", function () {
                savePreference("pageSize", pageSizeSelect.value);
                document.querySelectorAll("[data-ux-table]").forEach(function (table) {
                    table.dataset.pageSize = pageSizeSelect.value;
                    paginateTable(table);
                });
            });
        }
    }

    function debounce(fn, delay) {
        let timer;
        return function () {
            const args = arguments;
            clearTimeout(timer);
            timer = setTimeout(function () {
                fn.apply(null, args);
            }, delay);
        };
    }

    function initGlobalSearch() {
        const input = document.querySelector("[data-global-search-input]");
        const results = document.querySelector("[data-global-search-results]");
        if (!input || !results) {
            return;
        }

        const onSearch = debounce(function (value) {
            const query = value.trim();
            if (query.length < 2) {
                results.classList.add("d-none");
                results.innerHTML = "";
                return;
            }
            fetch("/global-search/?q=" + encodeURIComponent(query), {
                headers: { "X-Requested-With": "XMLHttpRequest" },
            })
                .then(function (resp) {
                    return resp.json();
                })
                .then(function (data) {
                    if (!data.results || !data.results.length) {
                        results.innerHTML = '<div class="search-item text-muted">No matches</div>';
                        results.classList.remove("d-none");
                        return;
                    }
                    results.innerHTML = data.results
                        .map(function (item) {
                            return '<a class="search-item" href="' + item.url + '"><strong>' + item.title + '</strong><small>' + item.subtitle + "</small></a>";
                        })
                        .join("");
                    results.classList.remove("d-none");
                })
                .catch(function () {
                    results.innerHTML = '<div class="search-item text-danger">Search failed</div>';
                    results.classList.remove("d-none");
                });
        }, 220);

        input.addEventListener("input", function () {
            onSearch(input.value);
        });

        document.addEventListener("click", function (event) {
            if (!results.contains(event.target) && event.target !== input) {
                results.classList.add("d-none");
            }
        });
    }

    function initNotificationCenter() {
        const button = document.querySelector("[data-notification-button]");
        const badge = document.querySelector("[data-notification-count]");
        const items = Array.from(document.querySelectorAll("[data-notification-item]"));
        const markReadButton = document.querySelector("[data-mark-all-read]");
        if (!button || !badge || !items.length) {
            return;
        }

        const key = "ux.notifications.lastSeen";
        const seenValue = localStorage.getItem(key);
        const seenDate = seenValue ? new Date(seenValue) : new Date(0);

        let unreadCount = 0;
        items.forEach(function (item) {
            const createdAt = new Date(item.dataset.createdAt || 0);
            if (createdAt > seenDate) {
                item.classList.add("notif-unread");
                unreadCount += 1;
            }
        });

        if (unreadCount > 0) {
            badge.textContent = String(unreadCount);
            badge.classList.remove("d-none");
        }

        function markAllRead() {
            localStorage.setItem(key, new Date().toISOString());
            items.forEach(function (item) {
                item.classList.remove("notif-unread");
            });
            badge.classList.add("d-none");
        }

        button.addEventListener("click", markAllRead);
        if (markReadButton) {
            markReadButton.addEventListener("click", function (event) {
                event.preventDefault();
                markAllRead();
            });
        }
    }

    function restoreFilterState() {
        document.querySelectorAll("[data-sticky-filters]").forEach(function (form) {
            const key = "ux.filters." + window.location.pathname + "." + (form.dataset.filterKey || "default");
            const saved = localStorage.getItem(key);
            if (saved) {
                try {
                    const values = JSON.parse(saved);
                    Object.keys(values).forEach(function (name) {
                        const input = form.querySelector("[name='" + name + "']");
                        if (input) {
                            input.value = values[name];
                        }
                    });
                } catch (error) {
                    localStorage.removeItem(key);
                }
            }

            form.addEventListener("submit", function () {
                const payload = {};
                Array.from(form.elements).forEach(function (field) {
                    if (field.name && field.type !== "submit") {
                        payload[field.name] = field.value;
                    }
                });
                localStorage.setItem(key, JSON.stringify(payload));
            });

            const resetButton = form.querySelector("[data-reset-filters]");
            if (resetButton) {
                resetButton.addEventListener("click", function () {
                    localStorage.removeItem(key);
                });
            }
        });
    }

    function parseComparableValue(value) {
        const clean = value.trim().replace(/,/g, "");
        const asNumber = Number(clean.replace(/[^0-9.-]/g, ""));
        if (!Number.isNaN(asNumber) && clean.match(/[0-9]/)) {
            return asNumber;
        }
        return clean.toLowerCase();
    }

    function sortTable(table, columnIndex, asc) {
        const tbody = table.querySelector("tbody");
        const rows = Array.from(tbody.querySelectorAll("tr")).filter(function (row) {
            return !row.classList.contains("ux-empty-row");
        });
        rows.sort(function (a, b) {
            const av = parseComparableValue((a.children[columnIndex] || {}).innerText || "");
            const bv = parseComparableValue((b.children[columnIndex] || {}).innerText || "");
            if (av > bv) {
                return asc ? 1 : -1;
            }
            if (av < bv) {
                return asc ? -1 : 1;
            }
            return 0;
        });
        rows.forEach(function (row) {
            tbody.appendChild(row);
        });
    }

    function paginateTable(table) {
        const tbody = table.querySelector("tbody");
        if (!tbody) {
            return;
        }
        const allRows = Array.from(tbody.querySelectorAll("tr")).filter(function (row) {
            return !row.classList.contains("ux-empty-row");
        });
        const defaultPageSize = getPreference("pageSize", "10");
        const pageSize = Number(table.dataset.pageSize || defaultPageSize || 10);
        const pageIndex = Number(table.dataset.page || 1);
        const start = (pageIndex - 1) * pageSize;
        const end = start + pageSize;

        allRows.forEach(function (row, idx) {
            row.classList.toggle("d-none", idx < start || idx >= end);
        });

        const pager = table.parentElement.querySelector("[data-table-pager]");
        if (!pager) {
            return;
        }
        const totalPages = Math.max(1, Math.ceil(allRows.length / pageSize));
        table.dataset.page = String(Math.min(pageIndex, totalPages));
        pager.innerHTML = "";

        const prev = document.createElement("button");
        prev.type = "button";
        prev.className = "btn btn-sm btn-outline-secondary";
        prev.textContent = "Previous";
        prev.disabled = Number(table.dataset.page) <= 1;
        prev.addEventListener("click", function () {
            table.dataset.page = String(Math.max(1, Number(table.dataset.page) - 1));
            paginateTable(table);
        });

        const label = document.createElement("span");
        label.className = "small text-muted";
        label.textContent = "Page " + table.dataset.page + " / " + totalPages;

        const next = document.createElement("button");
        next.type = "button";
        next.className = "btn btn-sm btn-outline-secondary";
        next.textContent = "Next";
        next.disabled = Number(table.dataset.page) >= totalPages;
        next.addEventListener("click", function () {
            table.dataset.page = String(Math.min(totalPages, Number(table.dataset.page) + 1));
            paginateTable(table);
        });

        pager.appendChild(prev);
        pager.appendChild(label);
        pager.appendChild(next);
    }

    function initTables() {
        document.querySelectorAll("[data-ux-table]").forEach(function (table) {
            table.classList.add("ux-table-ready");
            const headers = Array.from(table.querySelectorAll("thead th"));
            headers.forEach(function (th, index) {
                if (th.dataset.noSort === "1") {
                    return;
                }
                th.classList.add("sortable");
                th.tabIndex = 0;
                let asc = true;
                function triggerSort() {
                    asc = !asc;
                    sortTable(table, index, asc);
                    paginateTable(table);
                }
                th.addEventListener("click", triggerSort);
                th.addEventListener("keydown", function (event) {
                    if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        triggerSort();
                    }
                });
            });

            const toolbar = table.parentElement.querySelector("[data-table-tools]");
            if (toolbar) {
                const sizeSelect = toolbar.querySelector("[data-page-size]");
                if (sizeSelect) {
                    sizeSelect.value = getPreference("pageSize", "10");
                    table.dataset.pageSize = sizeSelect.value;
                    sizeSelect.addEventListener("change", function () {
                        table.dataset.pageSize = sizeSelect.value;
                        table.dataset.page = "1";
                        savePreference("pageSize", sizeSelect.value);
                        paginateTable(table);
                    });
                }

                const exportButton = toolbar.querySelector("[data-export-table]");
                if (exportButton) {
                    exportButton.addEventListener("click", function () {
                        const rows = Array.from(table.querySelectorAll("tr"));
                        const csv = rows
                            .map(function (row) {
                                return Array.from(row.querySelectorAll("th,td"))
                                    .map(function (cell) {
                                        return '"' + cell.innerText.replace(/"/g, '""') + '"';
                                    })
                                    .join(",");
                            })
                            .join("\n");
                        const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
                        const url = URL.createObjectURL(blob);
                        const link = document.createElement("a");
                        link.href = url;
                        link.download = (table.dataset.exportName || "table") + ".csv";
                        link.click();
                        URL.revokeObjectURL(url);
                    });
                }
            }

            table.dataset.page = "1";
            paginateTable(table);
        });
    }

    function initBulkActions() {
        const markAllPresent = document.querySelector("[data-mark-all-present]");
        const markAllAbsent = document.querySelector("[data-mark-all-absent]");
        const undoButton = document.querySelector("[data-undo-local]");
        const radios = Array.from(document.querySelectorAll("input[type='radio'][name^='status_']"));
        if (markAllPresent && radios.length) {
            markAllPresent.addEventListener("click", function () {
                radios.forEach(function (radio) {
                    if (radio.value === "Present") {
                        radio.checked = true;
                    }
                });
            });
        }
        if (markAllAbsent && radios.length) {
            markAllAbsent.addEventListener("click", function () {
                radios.forEach(function (radio) {
                    if (radio.value === "Absent") {
                        radio.checked = true;
                    }
                });
            });
        }
        if (undoButton && radios.length) {
            const snap = {};
            radios.forEach(function (radio) {
                if (radio.checked) {
                    snap[radio.name] = radio.value;
                }
            });
            undoButton.addEventListener("click", function () {
                radios.forEach(function (radio) {
                    if (snap[radio.name] === radio.value) {
                        radio.checked = true;
                    }
                });
            });
        }
    }

    function initOptimisticActions() {
        document.querySelectorAll("form[data-optimistic]").forEach(function (form) {
            form.addEventListener("submit", function () {
                const button = form.querySelector("button[type='submit']");
                if (button) {
                    button.disabled = true;
                    button.dataset.original = button.innerText;
                    button.innerText = "Saving...";
                }
            });
        });
    }

    function initDrafts() {
        document.querySelectorAll("form[data-draft-key]").forEach(function (form) {
            const key = "ux.draft." + form.dataset.draftKey;
            const saved = localStorage.getItem(key);
            if (saved) {
                try {
                    const payload = JSON.parse(saved);
                    Object.keys(payload).forEach(function (name) {
                        const field = form.querySelector("[name='" + name + "']");
                        if (field && !field.value) {
                            field.value = payload[name];
                        }
                    });
                } catch (error) {
                    localStorage.removeItem(key);
                }
            }

            form.addEventListener("input", debounce(function () {
                const payload = {};
                Array.from(form.elements).forEach(function (field) {
                    if (field.name && field.type !== "password" && field.type !== "hidden") {
                        payload[field.name] = field.value;
                    }
                });
                localStorage.setItem(key, JSON.stringify(payload));
            }, 250));

            form.addEventListener("submit", function () {
                localStorage.removeItem(key);
            });
        });
    }

    function initFormValidation() {
        document.querySelectorAll("form[data-inline-validate]").forEach(function (form) {
            form.setAttribute("novalidate", "novalidate");
            form.addEventListener("submit", function (event) {
                if (!form.checkValidity()) {
                    event.preventDefault();
                    event.stopPropagation();
                }
                form.classList.add("was-validated");
            });
        });
    }

    function initProgressBars() {
        document.querySelectorAll("[data-progress]").forEach(function (bar) {
            const value = Math.max(0, Math.min(100, Number(bar.dataset.progress || 0)));
            bar.style.width = value + "%";
        });
    }

    ready(function () {
        applyPreferences();
        initGlobalSearch();
        initNotificationCenter();
        restoreFilterState();
        initTables();
        initBulkActions();
        initOptimisticActions();
        initDrafts();
        initFormValidation();
        initProgressBars();
    });
})();
