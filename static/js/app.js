document.addEventListener("DOMContentLoaded", () => {
    // Sync browser/mobile device timezone to cookie so logged timestamps match local clock.
    try {
        const deviceTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
        if (deviceTz) {
            const encodedTz = encodeURIComponent(deviceTz);
            const hasSameTz = document.cookie
                .split(";")
                .some((part) => part.trim() === `gymbook_tz=${encodedTz}`);
            if (!hasSameTz) {
                document.cookie = `gymbook_tz=${encodedTz}; path=/; max-age=31536000; SameSite=Lax`;
            }
        }
    } catch (err) {
        // Fallback safely to server TIME_ZONE (Asia/Kolkata).
    }
    const toggleButtons = document.querySelectorAll("[data-toggle-password]");
    toggleButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const targetId = button.getAttribute("data-toggle-password");
            const input = targetId ? document.getElementById(targetId) : null;
            if (!input) {
                return;
            }
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            button.textContent = isHidden ? "Hide" : "Show";
            button.setAttribute("aria-pressed", String(isHidden));
            button.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
        });
    });

    const dismissButtons = document.querySelectorAll("[data-dismiss-alert]");
    dismissButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const alertBox = button.closest(".alert");
            if (alertBox) {
                const stack = alertBox.closest(".messages-stack");
                alertBox.remove();
                if (stack && stack.children.length === 0) {
                    stack.remove();
                }
            }
        });
    });

    // Dismissible 2-line page intro notes (persisted per page/user in localStorage).
    document.querySelectorAll("[data-dismissible-note]").forEach((noteBox) => {
        const noteKey = noteBox.getAttribute("data-dismissible-note");
        const storageKey = noteKey ? `dismissed_note_${noteKey}` : null;
        try {
            if (storageKey && localStorage.getItem(storageKey) === "1") {
                noteBox.remove();
                return;
            }
        } catch (err) {
            // Ignore storage errors in restricted browsing modes.
        }

        const closeBtn = noteBox.querySelector("[data-dismiss-note]");
        if (closeBtn) {
            closeBtn.addEventListener("click", () => {
                try {
                    if (storageKey) {
                        localStorage.setItem(storageKey, "1");
                    }
                } catch (err) {
                    // Ignore storage errors.
                }
                noteBox.remove();
            });
        }
    });

    const closeAllDownloadMenus = () => {
        document.querySelectorAll("[data-downloads-root]").forEach((root) => {
            const toggle = root.querySelector("[data-downloads-toggle]");
            const panel = root.querySelector("[data-downloads-menu]");
            if (panel) {
                panel.hidden = true;
                panel.classList.remove("is-open");
            }
            if (toggle) {
                toggle.setAttribute("aria-expanded", "false");
            }
        });
    };

    const escapeHtmlText = (str) => {
        const div = document.createElement("div");
        div.textContent = str == null ? "" : String(str);
        return div.innerHTML;
    };

    const refreshDownloadHistory = () => {
        const listEl = document.querySelector("[data-downloads-list]");
        const badgeEl = document.querySelector("[data-downloads-badge]");
        const countEl = document.querySelector("[data-downloads-count-text]");
        if (!listEl) return;

        fetch("/progress/downloads/", { credentials: "same-origin" })
            .then((res) => (res.ok ? res.json() : null))
            .then((data) => {
                if (!data) return;
                const count = Number(data.count || 0);
                const unreadCount = Number(
                    data.unread_count !== undefined ? data.unread_count : 0
                );
                if (badgeEl) {
                    badgeEl.textContent = String(unreadCount);
                    badgeEl.hidden = unreadCount === 0;
                }
                if (countEl) {
                    countEl.textContent = `${count} saved`;
                }
                const items = Array.isArray(data.items) ? data.items : [];
                if (!items.length) {
                    listEl.innerHTML = '<p class="downloads-empty-note">No photos downloaded yet.</p>';
                    return;
                }
                listEl.innerHTML = items
                    .map((item) => {
                        const datePart = item.entry_date_display
                            ? `Photo Date: ${escapeHtmlText(item.entry_date_display)} &bull; `
                            : "";
                        const pillCls = item.download_type === "bunch" ? " is-bunch" : "";
                        return `
                            <div class="download-history-item" role="menuitem">
                                <div class="download-item-top">
                                    <span class="download-item-label">${escapeHtmlText(item.label)}</span>
                                    <span class="download-type-pill${pillCls}">${escapeHtmlText(item.type_label)}</span>
                                </div>
                                <span class="download-item-meta">${datePart}${escapeHtmlText(item.downloaded_at_display)}</span>
                            </div>`;
                    })
                    .join("");
            })
            .catch(() => {
                // Keep existing list cleanly if network refresh fails.
            });
    };

    const triggerDirectDownload = (url) => {
        if (!url) return;
        const link = document.createElement("a");
        link.href = url;
        link.download = "";
        link.style.display = "none";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(refreshDownloadHistory, 700);
    };

    const closeAllUserMenus = () => {
        document.querySelectorAll("[data-user-menu-root]").forEach((root) => {
            const toggle = root.querySelector("[data-user-menu-toggle]");
            const panel = root.querySelector("[data-user-menu]");
            if (panel) {
                panel.hidden = true;
                panel.classList.remove("is-open");
            }
            if (toggle) {
                toggle.setAttribute("aria-expanded", "false");
            }
        });
    };

    const wireRestMutualExclusion = (checkboxes) => {
        checkboxes.forEach((checkbox) => {
            checkbox.addEventListener("change", () => {
                if (!checkbox.checked) {
                    return;
                }
                if (checkbox.value === "rest") {
                    checkboxes.forEach((other) => {
                        if (other.value !== "rest") {
                            other.checked = false;
                        }
                    });
                } else {
                    checkboxes.forEach((other) => {
                        if (other.value === "rest") {
                            other.checked = false;
                        }
                    });
                }
            });
        });
    };

    const splitModal = document.getElementById("split-modal");
    const splitModalTitle = document.getElementById("split-modal-title");
    const splitDayInput = document.getElementById("split-day-input");
    const splitCustomInput = document.getElementById("split-custom-input");
    const splitCheckboxes = document.querySelectorAll("[data-split-checkbox]");

    const editWorkoutModal = document.getElementById("edit-workout-modal");
    const editWorkoutSubtitle = document.getElementById("edit-workout-subtitle");
    const editSelectedDateInput = document.getElementById("edit-selected-date-input");
    const editCustomInput = document.getElementById("edit-custom-input");
    const editSplitCheckboxes = document.querySelectorAll("[data-edit-split-checkbox]");

    const logVariationModal = document.getElementById("log-variation-modal");
    const logModalTitle = document.getElementById("log-modal-title");
    const logModalSubtitle = document.getElementById("log-modal-subtitle");
    const logSelectedDateInput = document.getElementById("log-selected-date-input");
    const logCategoryKeyInput = document.getElementById("log-category-key-input");
    const logVariationNameInput = document.getElementById("log-variation-name-input");
    const logWeightModeInput = document.getElementById("log-weight-mode-input");
    const logCardioSection = document.getElementById("log-cardio-section");
    const logDurationMinutesInput = document.getElementById("log-duration-minutes");
    const logSetsGroup = document.getElementById("log-sets-group");
    const logSetsCountSelect = document.getElementById("log-sets-count");
    const logWeightToggleWrap = document.getElementById("log-weight-toggle-wrap");
    const logWeightToggleCheckbox = document.getElementById("log-weight-toggle-checkbox");
    const logWeightToggleLabel = document.getElementById("log-weight-toggle-label");
    const logSetsRowsContainer = document.getElementById("log-sets-rows");

    const activeLogModalState = {
        trackingMode: "weighted",
        optionalWeight: false,
        includeWeight: true,
    };

    const closeModal = (modalEl) => {
        if (!modalEl) {
            return;
        }
        modalEl.hidden = true;
        modalEl.classList.remove("is-open");
    };

    const formatLocalDate = (isoDate) => {
        const parts = isoDate.split("-").map(Number);
        if (parts.length !== 3 || parts.some(Number.isNaN)) {
            return { localDate: null, formattedDate: "", weekdayIndex: -1 };
        }
        const [year, month, day] = parts;
        const localDate = new Date(year, month - 1, day);
        const weekdayIndex = (localDate.getDay() + 6) % 7;
        const formattedDate = localDate.toLocaleDateString("en-US", {
            weekday: "long",
            month: "short",
            day: "numeric",
            year: "numeric",
        });
        return { localDate, formattedDate, weekdayIndex };
    };

    const snapshotCurrentSetRows = () => {
        if (!logSetsRowsContainer) {
            return [];
        }
        return Array.from(logSetsRowsContainer.querySelectorAll(".log-set-row")).map((row) => {
            const weightEl = row.querySelector('input[name="set_weight"]');
            const repsEl = row.querySelector('input[name="set_reps"]');
            return {
                weight: weightEl ? weightEl.value : "",
                reps: repsEl ? repsEl.value : "",
            };
        });
    };

    const renderSetRows = (setsCount, presetValues = [], includeWeight = true) => {
        if (!logSetsRowsContainer) {
            return;
        }
        logSetsRowsContainer.replaceChildren();

        for (let idx = 1; idx <= setsCount; idx += 1) {
            const preset = presetValues[idx - 1] || {};
            const row = document.createElement("div");
            row.className = includeWeight ? "log-set-row" : "log-set-row is-bodyweight";

            const setLabel = document.createElement("span");
            setLabel.className = "log-set-label";
            setLabel.textContent = `Set ${idx}`;
            row.appendChild(setLabel);

            if (includeWeight) {
                const weightWrap = document.createElement("div");
                weightWrap.className = "input-with-unit";
                const weightInput = document.createElement("input");
                weightInput.type = "number";
                weightInput.name = "set_weight";
                weightInput.step = "0.5";
                weightInput.min = "0";
                weightInput.max = "2000";
                weightInput.required = true;
                weightInput.className = "form-input";
                weightInput.placeholder = "Weight";
                weightInput.setAttribute("aria-label", `Set ${idx} weight in kg`);
                if (preset.weight !== undefined && preset.weight !== null && preset.weight !== "") {
                    weightInput.value = String(preset.weight);
                }
                const kgUnit = document.createElement("span");
                kgUnit.className = "input-unit";
                kgUnit.textContent = "kg";
                weightWrap.appendChild(weightInput);
                weightWrap.appendChild(kgUnit);
                row.appendChild(weightWrap);
            }

            const repsWrap = document.createElement("div");
            repsWrap.className = "input-with-unit";
            const repsInput = document.createElement("input");
            repsInput.type = "number";
            repsInput.name = "set_reps";
            repsInput.step = "1";
            repsInput.min = "1";
            repsInput.max = "500";
            repsInput.required = true;
            repsInput.className = "form-input";
            repsInput.placeholder = "Reps";
            repsInput.setAttribute("aria-label", `Set ${idx} reps`);
            if (preset.reps !== undefined && preset.reps !== null && preset.reps !== "") {
                repsInput.value = String(preset.reps);
            }
            const repsUnit = document.createElement("span");
            repsUnit.className = "input-unit";
            repsUnit.textContent = "reps";
            repsWrap.appendChild(repsInput);
            repsWrap.appendChild(repsUnit);
            row.appendChild(repsWrap);

            logSetsRowsContainer.appendChild(row);
        }
    };

    const syncLogModalFields = (presetSets = null) => {
        const isCardio = activeLogModalState.trackingMode === "cardio";
        if (logCardioSection) {
            logCardioSection.hidden = !isCardio;
        }
        if (logDurationMinutesInput) {
            logDurationMinutesInput.required = isCardio;
            logDurationMinutesInput.disabled = !isCardio;
        }
        if (logSetsGroup) {
            logSetsGroup.hidden = isCardio;
        }
        if (logSetsCountSelect) {
            logSetsCountSelect.disabled = isCardio;
        }
        if (logWeightModeInput) {
            logWeightModeInput.value = activeLogModalState.includeWeight ? "weighted" : "bodyweight";
        }
        if (isCardio) {
            if (logWeightToggleWrap) {
                logWeightToggleWrap.hidden = true;
            }
            if (logSetsRowsContainer) {
                logSetsRowsContainer.hidden = true;
                logSetsRowsContainer.replaceChildren();
            }
            return;
        }

        if (logSetsRowsContainer) {
            logSetsRowsContainer.hidden = false;
        }
        const count = logSetsCountSelect
            ? Math.min(10, Math.max(1, parseInt(logSetsCountSelect.value, 10) || 3))
            : 3;
        const values = Array.isArray(presetSets) ? presetSets : snapshotCurrentSetRows();
        renderSetRows(count, values, activeLogModalState.includeWeight);
    };

    if (splitModal) {
        wireRestMutualExclusion(splitCheckboxes);
    }
    if (editWorkoutModal) {
        wireRestMutualExclusion(editSplitCheckboxes);
    }
    if (logSetsCountSelect) {
        logSetsCountSelect.addEventListener("change", () => {
            syncLogModalFields();
        });
    }
    if (logWeightToggleCheckbox) {
        logWeightToggleCheckbox.addEventListener("change", () => {
            if (activeLogModalState.trackingMode === "bodyweight") {
                activeLogModalState.includeWeight = logWeightToggleCheckbox.checked;
            } else {
                activeLogModalState.includeWeight = !logWeightToggleCheckbox.checked;
            }
            syncLogModalFields();
        });
    }

    // Live date selection & workout variation unlock logic.
    const scheduleDataEl = document.getElementById("workout-schedule-data");
    const dateInput = document.getElementById("workout-date-input");
    const clearDateBtn = document.getElementById("clear-date-btn");
    const editWorkoutBtn = document.getElementById("edit-workout-btn");
    const dateStatusEl = document.getElementById("date-status-readout");
    const restDayNotice = document.getElementById("rest-day-notice");
    const skippedDayNotice = document.getElementById("skipped-day-notice");
    const variationsContainer = document.getElementById("variations-container");

    let scheduleData = { weekly: {}, overrides: {}, logged_workouts: {} };

    if (scheduleDataEl && dateInput && variationsContainer) {
        try {
            scheduleData = JSON.parse(scheduleDataEl.textContent || "{}");
        } catch (err) {
            scheduleData = { weekly: {}, overrides: {}, logged_workouts: {} };
        }

        const originalOrder = Array.from(
            variationsContainer.querySelectorAll(".variation-category")
        );

        const updateLoggedBadgesForDate = (isoDate) => {
            const logsForDate =
                (isoDate &&
                    scheduleData.logged_workouts &&
                    scheduleData.logged_workouts[isoDate]) ||
                {};
            variationsContainer.querySelectorAll("[data-variation-card]").forEach((cardBtn) => {
                const badge = cardBtn.querySelector("[data-variation-logged]");
                if (!badge) {
                    return;
                }
                const catKey = cardBtn.getAttribute("data-category-key") || "";
                const varName = cardBtn.getAttribute("data-variation-name") || "";
                const entryData = logsForDate[`${catKey}::${varName}`];
                const sets = entryData && Array.isArray(entryData.sets)
                    ? entryData.sets
                    : Array.isArray(entryData)
                        ? entryData
                        : [];
                const durationMin = entryData && entryData.duration_minutes ? entryData.duration_minutes : null;
                if (durationMin) {
                    badge.textContent = `${durationMin} min logged`;
                    badge.hidden = false;
                } else if (sets.length > 0) {
                    badge.textContent = `${sets.length} ${sets.length === 1 ? "set" : "sets"} logged`;
                    badge.hidden = false;
                } else {
                    badge.hidden = true;
                }
            });
        };

        const updateStatusReadout = ({
            hasDate,
            formattedDate,
            summaryText,
            dayName,
            isOverride,
        }) => {
            if (!dateStatusEl) {
                return;
            }
            dateStatusEl.replaceChildren();
            if (!hasDate) {
                const emptySpan = document.createElement("span");
                emptySpan.className = "date-status-empty";
                emptySpan.textContent =
                    "Select a date to unlock that day's workout variations.";
                dateStatusEl.appendChild(emptySpan);
                return;
            }

            const daySpan = document.createElement("span");
            daySpan.className = "date-status-day";
            daySpan.textContent = formattedDate;
            dateStatusEl.appendChild(daySpan);

            const splitSpan = document.createElement("span");
            splitSpan.className = "date-status-split";
            splitSpan.textContent = summaryText
                ? `Split: ${summaryText}`
                : `No split saved for ${dayName} yet`;
            dateStatusEl.appendChild(splitSpan);

            if (isOverride) {
                const badge = document.createElement("span");
                badge.className = "override-badge";
                badge.textContent = "Changed for this day only";
                dateStatusEl.appendChild(badge);
            }
        };

        const applySelectedDate = (isoDate) => {
            if (!isoDate) {
                updateStatusReadout({ hasDate: false });
                if (clearDateBtn) {
                    clearDateBtn.hidden = true;
                }
                if (restDayNotice) {
                    restDayNotice.hidden = true;
                }
                if (skippedDayNotice) {
                    skippedDayNotice.hidden = true;
                }
                if (editWorkoutBtn) {
                    editWorkoutBtn.disabled = true;
                    editWorkoutBtn.setAttribute("data-selected-keys", "");
                    editWorkoutBtn.setAttribute("data-custom-note", "");
                }
                originalOrder.forEach((section) => {
                    section.classList.remove("is-enabled");
                    section.classList.add("is-disabled", "is-collapsed");
                    section.setAttribute("aria-disabled", "true");
                    const collapseBtn = section.querySelector(":scope > .variation-category-header [data-collapse-toggle]");
                    const collapseBody = section.querySelector(":scope > [data-collapse-body]");
                    if (collapseBtn && collapseBody) {
                        collapseBody.hidden = true;
                        collapseBtn.setAttribute("aria-expanded", "false");
                        collapseBtn.textContent = "+";
                    }
                    const badge = section.querySelector("[data-category-state]");
                    if (badge) {
                        badge.textContent = "Disabled";
                    }
                    section.querySelectorAll("[data-variation-card]").forEach((cardBtn) => {
                        cardBtn.disabled = true;
                        cardBtn.setAttribute("aria-disabled", "true");
                    });
                    variationsContainer.appendChild(section);
                });
                updateLoggedBadgesForDate("");
                const cleanUrl = new URL(window.location.href);
                cleanUrl.searchParams.delete("date");
                window.history.replaceState({}, "", cleanUrl.toString());
                return;
            }

            const { localDate, formattedDate, weekdayIndex } = formatLocalDate(isoDate);
            if (!localDate) {
                return;
            }

            const override = scheduleData.overrides
                ? scheduleData.overrides[isoDate]
                : null;
            const weekly = scheduleData.weekly
                ? scheduleData.weekly[String(weekdayIndex)]
                : null;

            const activeEntry = override || weekly || {};
            const keys = Array.isArray(activeEntry.keys) ? activeEntry.keys : [];
            const customNote = activeEntry.custom_note || "";
            const summaryText = activeEntry.summary_text || "";
            const dayName = (weekly && weekly.day_name) || "";
            const isOverride = Boolean(override);
            const activeKeySet = new Set(keys);
            const isSkipped = activeKeySet.has("skipped");
            const isRestOnly = keys.length === 1 && keys[0] === "rest";

            updateStatusReadout({
                hasDate: true,
                formattedDate,
                summaryText,
                dayName,
                isOverride,
            });

            if (clearDateBtn) {
                clearDateBtn.hidden = false;
            }
            if (restDayNotice) {
                restDayNotice.hidden = !isRestOnly;
            }
            if (skippedDayNotice) {
                skippedDayNotice.hidden = !isSkipped;
            }
            if (editWorkoutBtn) {
                editWorkoutBtn.disabled = false;
                editWorkoutBtn.setAttribute("data-selected-keys", keys.join(","));
                editWorkoutBtn.setAttribute("data-custom-note", customNote);
            }
            if (editSelectedDateInput) {
                editSelectedDateInput.value = isoDate;
            }
            if (editWorkoutSubtitle) {
                editWorkoutSubtitle.textContent = formattedDate;
            }

            const enabledSections = [];
            const disabledSections = [];

            originalOrder.forEach((section) => {
                const catKey = section.getAttribute("data-category-key") || "";
                const isEnabled = activeKeySet.has(catKey);
                section.classList.toggle("is-enabled", isEnabled);
                section.classList.toggle("is-disabled", !isEnabled);
                section.setAttribute("aria-disabled", isEnabled ? "false" : "true");
                section.classList.toggle("is-collapsed", !isEnabled);
                const collapseBtn = section.querySelector(":scope > .variation-category-header [data-collapse-toggle]");
                const collapseBody = section.querySelector(":scope > [data-collapse-body]");
                if (collapseBtn && collapseBody) {
                    collapseBody.hidden = !isEnabled;
                    collapseBtn.setAttribute("aria-expanded", isEnabled ? "true" : "false");
                    collapseBtn.textContent = isEnabled ? "\u2212" : "+";
                }
                const badge = section.querySelector("[data-category-state]");
                if (badge) {
                    badge.textContent = isEnabled ? "Active Split" : "Disabled";
                }
                section.querySelectorAll("[data-variation-card]").forEach((cardBtn) => {
                    cardBtn.disabled = !isEnabled;
                    cardBtn.setAttribute("aria-disabled", isEnabled ? "false" : "true");
                });
                if (isEnabled) {
                    enabledSections.push(section);
                } else {
                    disabledSections.push(section);
                }
            });

            [...enabledSections, ...disabledSections].forEach((section) => {
                variationsContainer.appendChild(section);
            });

            updateLoggedBadgesForDate(isoDate);

            const nextUrl = new URL(window.location.href);
            nextUrl.searchParams.set("date", isoDate);
            window.history.replaceState({}, "", nextUrl.toString());
        };

        dateInput.addEventListener("change", () => {
            applySelectedDate(dateInput.value);
        });

        if (clearDateBtn) {
            clearDateBtn.addEventListener("click", () => {
                dateInput.value = "";
                applySelectedDate("");
            });
        }
    }

    document.querySelectorAll("[data-open-date-picker]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const targetId = btn.getAttribute("data-open-date-picker");
            const input = targetId ? document.getElementById(targetId) : null;
            if (!input) return;
            input.focus();
            if (typeof input.showPicker === "function") {
                try {
                    input.showPicker();
                    return;
                } catch (err) {
                    // Fall through cleanly if browser blocks showPicker outside gesture.
                }
            }
            input.click();
        });
    });

    document.addEventListener("click", (event) => {
        const variationCard = event.target.closest("[data-variation-card]");
        if (variationCard && logVariationModal && !variationCard.disabled) {
            const isoDate = dateInput ? dateInput.value : "";
            if (!isoDate) {
                return;
            }
            const categoryKey = variationCard.getAttribute("data-category-key") || "";
            const categoryLabel = variationCard.getAttribute("data-category-label") || "";
            const variationName = variationCard.getAttribute("data-variation-name") || "";
            const variationEmoji = variationCard.getAttribute("data-variation-emoji") || "";
            const trackingMode = variationCard.getAttribute("data-tracking-mode") || "weighted";
            const optionalWeight = variationCard.getAttribute("data-optional-weight") === "1";
            const { formattedDate } = formatLocalDate(isoDate);

            const logsForDate =
                (scheduleData.logged_workouts &&
                    scheduleData.logged_workouts[isoDate]) ||
                {};
            const existingEntry = logsForDate[`${categoryKey}::${variationName}`];
            const existingSets = existingEntry && Array.isArray(existingEntry.sets)
                ? existingEntry.sets
                : Array.isArray(existingEntry)
                    ? existingEntry
                    : [];
            const existingDuration = existingEntry && existingEntry.duration_minutes
                ? existingEntry.duration_minutes
                : "";
            const initialSetsCount = existingSets.length
                ? Math.min(10, Math.max(1, existingSets.length))
                : 3;

            activeLogModalState.trackingMode = trackingMode;
            activeLogModalState.optionalWeight = optionalWeight;

            if (logModalTitle) {
                logModalTitle.textContent = `${variationEmoji} ${variationName}`.trim();
            }
            if (logModalSubtitle) {
                logModalSubtitle.textContent = `${formattedDate} • ${categoryLabel}`;
            }
            if (logSelectedDateInput) {
                logSelectedDateInput.value = isoDate;
            }
            if (logCategoryKeyInput) {
                logCategoryKeyInput.value = categoryKey;
            }
            if (logVariationNameInput) {
                logVariationNameInput.value = variationName;
            }
            if (logSetsCountSelect) {
                logSetsCountSelect.value = String(initialSetsCount);
            }
            if (logDurationMinutesInput) {
                logDurationMinutesInput.value = existingDuration ? String(existingDuration) : "";
            }

            if (trackingMode === "cardio") {
                activeLogModalState.includeWeight = false;
                if (logWeightToggleWrap) {
                    logWeightToggleWrap.hidden = true;
                }
            } else if (trackingMode === "bodyweight") {
                const hasAddedWeight = optionalWeight && existingSets.some((s) => parseFloat(s.weight) > 0);
                activeLogModalState.includeWeight = hasAddedWeight;
                if (logWeightToggleWrap && logWeightToggleCheckbox && logWeightToggleLabel) {
                    logWeightToggleWrap.hidden = !optionalWeight;
                    logWeightToggleLabel.textContent = "Add extra weight (plate / dumbbell)";
                    logWeightToggleCheckbox.checked = hasAddedWeight;
                }
            } else {
                const savedBodyweightOnly =
                    optionalWeight &&
                    existingSets.length > 0 &&
                    existingSets.every((s) => parseFloat(s.weight) === 0);
                activeLogModalState.includeWeight = !savedBodyweightOnly;
                if (logWeightToggleWrap && logWeightToggleCheckbox && logWeightToggleLabel) {
                    logWeightToggleWrap.hidden = !optionalWeight;
                    logWeightToggleLabel.textContent = "Bodyweight only (no added weight)";
                    logWeightToggleCheckbox.checked = savedBodyweightOnly;
                }
            }

            syncLogModalFields(existingSets);
            logVariationModal.hidden = false;
            logVariationModal.classList.add("is-open");
            return;
        }

        const dayCard = event.target.closest("[data-day-card]");
        if (dayCard && splitModal) {
            const dayIndex = dayCard.getAttribute("data-day-index") || "0";
            const dayName = dayCard.getAttribute("data-day-name") || "Monday";
            const selectedCsv = dayCard.getAttribute("data-selected-keys") || "";
            const selectedSet = new Set(
                selectedCsv
                    .split(",")
                    .map((v) => v.trim())
                    .filter(Boolean)
            );
            const customNote = dayCard.getAttribute("data-custom-note") || "";

            if (splitModalTitle) {
                splitModalTitle.textContent = `Enter ${dayName} Splits`;
            }
            if (splitDayInput) {
                splitDayInput.value = dayIndex;
            }
            if (splitCustomInput) {
                splitCustomInput.value = customNote;
            }
            splitCheckboxes.forEach((checkbox) => {
                checkbox.checked = selectedSet.has(checkbox.value);
            });

            splitModal.hidden = false;
            splitModal.classList.add("is-open");
            return;
        }

        const openEditBtn = event.target.closest("[data-open-edit-workout]");
        if (openEditBtn && editWorkoutModal && !openEditBtn.disabled) {
            const selectedCsv = openEditBtn.getAttribute("data-selected-keys") || "";
            const selectedSet = new Set(
                selectedCsv
                    .split(",")
                    .map((v) => v.trim())
                    .filter(Boolean)
            );
            const customNote = openEditBtn.getAttribute("data-custom-note") || "";

            if (editSelectedDateInput && dateInput) {
                editSelectedDateInput.value = dateInput.value;
            }
            if (editCustomInput) {
                editCustomInput.value = customNote;
            }
            editSplitCheckboxes.forEach((checkbox) => {
                checkbox.checked = selectedSet.has(checkbox.value);
            });

            editWorkoutModal.hidden = false;
            editWorkoutModal.classList.add("is-open");
            return;
        }

        const collapseBtn = event.target.closest("[data-collapse-toggle]");
        if (collapseBtn) {
            const container = collapseBtn.closest("[data-collapsible]");
            const body = container
                ? container.querySelector(":scope > [data-collapse-body]")
                : null;
            if (container && body) {
                const isOpen = body.hidden;
                body.hidden = !isOpen;
                collapseBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
                collapseBtn.textContent = isOpen ? "\u2212" : "+";
                collapseBtn.setAttribute("aria-label", isOpen ? "Collapse section" : "Expand section");
                collapseBtn.setAttribute("title", isOpen ? "Collapse" : "Expand");
                container.classList.toggle("is-collapsed", !isOpen);
                if (isOpen && typeof window.__renderAnalyticsCharts === "function") {
                    window.__renderAnalyticsCharts();
                }
            }
            return;
        }

        const openPhotoBtn = event.target.closest("[data-open-photo-modal]");
        const photoLightbox = document.getElementById("progress-photo-lightbox");
        if (openPhotoBtn && photoLightbox) {
            const imgEl = document.getElementById("lightbox-image");
            const captionEl = document.getElementById("lightbox-caption");
            const downloadLink = document.getElementById("lightbox-download-link");
            const photoUrl = openPhotoBtn.getAttribute("data-photo-url") || "";
            const downloadUrl = openPhotoBtn.getAttribute("data-download-url") || "";
            const photoCaption =
                openPhotoBtn.getAttribute("data-photo-caption") || "Progress Photo";
            if (imgEl && photoUrl) {
                imgEl.src = photoUrl;
                imgEl.alt = photoCaption;
            }
            if (captionEl) {
                captionEl.textContent = photoCaption;
            }
            if (downloadLink) {
                if (downloadUrl) {
                    downloadLink.href = downloadUrl;
                    downloadLink.hidden = false;
                } else {
                    downloadLink.hidden = true;
                }
            }
            photoLightbox.hidden = false;
            photoLightbox.classList.add("is-open");
            return;
        }

        const openBmiBtn = event.target.closest("[data-open-bmi-modal]");
        const bmiModal = document.getElementById("bmi-reference-modal");
        if (openBmiBtn && bmiModal) {
            if (typeof window.__refreshBmiReferenceModal === "function") {
                window.__refreshBmiReferenceModal();
            }
            bmiModal.hidden = false;
            bmiModal.classList.add("is-open");
            return;
        }

        if (
            bmiModal &&
            (event.target.closest("[data-close-bmi-modal]") ||
                event.target === bmiModal)
        ) {
            closeModal(bmiModal);
            return;
        }

        const openNewTargetBtn = event.target.closest("[data-open-new-target-modal]");
        const newTargetModal = document.getElementById("new-target-modal");
        if (openNewTargetBtn && newTargetModal) {
            newTargetModal.hidden = false;
            newTargetModal.classList.add("is-open");
            return;
        }

        if (
            newTargetModal &&
            (event.target.closest("[data-close-new-target-modal]") ||
                event.target === newTargetModal)
        ) {
            closeModal(newTargetModal);
            return;
        }

        if (
            photoLightbox &&
            (event.target.closest("[data-close-photo-modal]") ||
                event.target === photoLightbox)
        ) {
            closeModal(photoLightbox);
            return;
        }

        if (
            event.target.closest("[data-close-split-modal]") ||
            (splitModal && event.target === splitModal)
        ) {
            closeModal(splitModal);
            return;
        }

        if (
            event.target.closest("[data-close-edit-modal]") ||
            (editWorkoutModal && event.target === editWorkoutModal)
        ) {
            closeModal(editWorkoutModal);
            return;
        }

        if (
            event.target.closest("[data-close-log-modal]") ||
            (logVariationModal && event.target === logVariationModal)
        ) {
            closeModal(logVariationModal);
            return;
        }

        const foodModal = document.getElementById("food-log-modal");
        if (event.target.closest("[data-close-food-modal]") || event.target === foodModal) {
            closeModal(foodModal);
            return;
        }

        const foodEditModal = document.getElementById("food-edit-modal");
        if (event.target.closest("[data-close-food-edit-modal]") || event.target === foodEditModal) {
            closeModal(foodEditModal);
            return;
        }

        const foodDeleteModal = document.getElementById("food-delete-modal");
        if (event.target.closest("[data-close-food-delete-modal]") || event.target === foodDeleteModal) {
            closeModal(foodDeleteModal);
            return;
        }

        const openFoodEditBtn = event.target.closest("[data-open-food-edit-modal]");
        if (openFoodEditBtn && foodEditModal) {
            const setVal = (id, val) => {
                const el = document.getElementById(id);
                if (el) el.value = val;
            };
            const key = openFoodEditBtn.getAttribute("data-food-key") || "";
            const name = openFoodEditBtn.getAttribute("data-food-name") || "";
            const category = openFoodEditBtn.getAttribute("data-food-category") || "grains_breakfast";
            const unit = openFoodEditBtn.getAttribute("data-food-unit") || "g";
            const baseQty = openFoodEditBtn.getAttribute("data-food-base-qty") || "100";
            const kcal = openFoodEditBtn.getAttribute("data-food-kcal") || "";
            const protein = openFoodEditBtn.getAttribute("data-food-protein") || "";
            const carbs = openFoodEditBtn.getAttribute("data-food-carbs") || "";
            const fat = openFoodEditBtn.getAttribute("data-food-fat") || "";
            const note = openFoodEditBtn.getAttribute("data-food-note") || "";
            const isVeg = openFoodEditBtn.getAttribute("data-food-is-veg") === "1";

            setVal("edit-food-key-input", key);
            setVal("edit-food-name", name);
            setVal("edit-food-category", category);
            setVal("edit-food-unit", unit);
            setVal("edit-food-base-qty", baseQty);
            setVal("edit-food-kcal", kcal);
            setVal("edit-food-protein", protein);
            setVal("edit-food-carbs", carbs);
            setVal("edit-food-fat", fat);
            setVal("edit-food-note", note);
            const vegCb = document.getElementById("edit-food-is-veg");
            if (vegCb) vegCb.checked = isVeg;
            const titleEl = document.getElementById("food-edit-modal-title");
            if (titleEl) titleEl.textContent = name ? `Edit ${name}` : "Edit Food Item";

            foodEditModal.hidden = false;
            foodEditModal.classList.add("is-open");
            const focusTarget = kcal ? document.getElementById("edit-food-name") : document.getElementById("edit-food-kcal");
            if (focusTarget) focusTarget.focus();
            return;
        }

        if (event.target.closest("[data-dismiss-import-summary]")) {
            const summaryBox = event.target.closest("[data-import-summary]");
            if (summaryBox) summaryBox.remove();
            return;
        }

        const openFoodBtn = event.target.closest("[data-open-food-modal]");
        if (openFoodBtn && foodModal) {
            const key = openFoodBtn.getAttribute("data-food-key") || "";
            const name = openFoodBtn.getAttribute("data-food-name") || "Food";
            const emoji = openFoodBtn.getAttribute("data-food-emoji") || "";
            const unit = openFoodBtn.getAttribute("data-food-unit") || "g";
            const unitShort = openFoodBtn.getAttribute("data-food-unit-short") || unit;
            const unitFull = openFoodBtn.getAttribute("data-food-unit-full") || unit;
            const isCountable = openFoodBtn.getAttribute("data-food-countable") === "1";
            const baseQty = Number(openFoodBtn.getAttribute("data-food-base-qty") || "100");
            const defaultQty = Number(openFoodBtn.getAttribute("data-food-default-qty") || (isCountable ? "1" : "100"));
            const kcal = Number(openFoodBtn.getAttribute("data-food-kcal") || "0") || 0;
            const protein = Number(openFoodBtn.getAttribute("data-food-protein") || "0") || 0;
            const carbs = Number(openFoodBtn.getAttribute("data-food-carbs") || "0") || 0;
            const fat = Number(openFoodBtn.getAttribute("data-food-fat") || "0") || 0;
            const note = openFoodBtn.getAttribute("data-food-note") || "";

            foodModal.__meta = { baseQty, kcal, protein, carbs, fat };

            const titleEl = document.getElementById("food-modal-title");
            const subEl = document.getElementById("food-modal-subtitle");
            const keyInput = document.getElementById("food-modal-key-input");
            const qtyLabel = document.getElementById("food-modal-qty-label");
            const qtyInput = document.getElementById("food-modal-qty-input");
            const unitBadge = document.getElementById("food-modal-unit-badge");
            const presetsEl = document.getElementById("food-modal-presets");

            if (titleEl) titleEl.textContent = `${emoji} ${name}`;
            if (subEl) subEl.textContent = `${note ? note + " • " : ""}${kcal} kcal, ${protein}g protein per ${baseQty} ${unitShort}`;
            if (keyInput) keyInput.value = key;
            if (qtyLabel) qtyLabel.textContent = isCountable ? `How many ${unitFull}?` : `How many ${unitFull}?`;
            if (unitBadge) unitBadge.textContent = unitShort;
            if (qtyInput) {
                qtyInput.step = "any";
                qtyInput.min = "0.01";
                qtyInput.value = String(defaultQty);
            }
            if (presetsEl) {
                const presets = isCountable
                    ? (unit === "piece" && defaultQty >= 6 ? [4, 6, 8, 10, 15] : [1, 2, 3, 4, 6])
                    : unit === "ml"
                    ? [100, 200, 250, 300, 500]
                    : [30, 40, 50, 100, 150, 200];
                presetsEl.innerHTML = presets
                    .map(
                        (v) =>
                            `<button type="button" class="food-preset-btn" data-food-preset="${v}">${v} ${unitShort}</button>`
                    )
                    .join("");
            }

            const updateFoodLivePreview = () => {
                const meta = foodModal.__meta;
                const q = Math.max(0, Number(qtyInput ? qtyInput.value : 0) || 0);
                const factor = q / (meta.baseQty || 1);
                const fmt = (n) => (Math.round(n * 10) / 10).toString();
                const pk = document.getElementById("food-prev-kcal");
                const pp = document.getElementById("food-prev-prot");
                const pc = document.getElementById("food-prev-carbs");
                const pf = document.getElementById("food-prev-fat");
                if (pk) pk.textContent = `${fmt(meta.kcal * factor)} kcal`;
                if (pp) pp.textContent = `${fmt(meta.protein * factor)} g`;
                if (pc) pc.textContent = `${fmt(meta.carbs * factor)} g`;
                if (pf) pf.textContent = `${fmt(meta.fat * factor)} g`;
            };

            if (qtyInput && qtyInput.dataset.liveBound !== "1") {
                qtyInput.dataset.liveBound = "1";
                qtyInput.addEventListener("input", () => {
                    const m = foodModal.__meta;
                    if (!m) return;
                    const q = Math.max(0, Number(qtyInput.value) || 0);
                    const factor = q / (m.baseQty || 1);
                    const fmt = (n) => (Math.round(n * 10) / 10).toString();
                    document.getElementById("food-prev-kcal").textContent = `${fmt(m.kcal * factor)} kcal`;
                    document.getElementById("food-prev-prot").textContent = `${fmt(m.protein * factor)} g`;
                    document.getElementById("food-prev-carbs").textContent = `${fmt(m.carbs * factor)} g`;
                    document.getElementById("food-prev-fat").textContent = `${fmt(m.fat * factor)} g`;
                });
            }

            updateFoodLivePreview();
            foodModal.hidden = false;
            foodModal.classList.add("is-open");
            if (qtyInput) qtyInput.focus();
            return;
        }

        const presetBtn = event.target.closest("[data-food-preset]");
        if (presetBtn) {
            const qtyInput = document.getElementById("food-modal-qty-input");
            if (qtyInput) {
                qtyInput.value = presetBtn.getAttribute("data-food-preset") || "1";
                qtyInput.dispatchEvent(new Event("input"));
            }
            return;
        }

        const pieDatesModal = document.getElementById("pie-slice-dates-modal");
        if (event.target.closest("[data-close-pie-modal]") || event.target === pieDatesModal) {
            closeModal(pieDatesModal);
            return;
        }

        const downloadModal = document.getElementById("photo-download-modal");
        if (event.target.closest("[data-close-download-modal]") || event.target === downloadModal) {
            closeModal(downloadModal);
            return;
        }

        const photoDlTrigger = event.target.closest("[data-photo-download-trigger]");
        if (photoDlTrigger) {
            const singleUrl = photoDlTrigger.getAttribute("data-single-url") || "";
            const bunchUrl = photoDlTrigger.getAttribute("data-bunch-url") || "";
            const count = Number(photoDlTrigger.getAttribute("data-photo-count") || "1");
            const label = photoDlTrigger.getAttribute("data-photo-label") || "This photo";
            const dateText = photoDlTrigger.getAttribute("data-photo-date") || "";

            if (count <= 1 || !bunchUrl || !downloadModal) {
                triggerDirectDownload(singleUrl);
                return;
            }

            const subtitle = document.getElementById("download-modal-subtitle");
            const bunchLink = document.getElementById("download-bunch-link");
            const singleLink = document.getElementById("download-single-link");
            const indList = document.getElementById("download-individual-list");
            if (subtitle) {
                subtitle.textContent = `${dateText} has ${count} photos. Download only "${label}" or all as a ZIP file.`;
            }
            if (bunchLink) {
                bunchLink.href = bunchUrl;
                bunchLink.textContent = `Download All ${count} Photos (ZIP)`;
            }
            if (singleLink) {
                singleLink.href = singleUrl;
                singleLink.textContent = `Download Only: ${label}`;
                singleLink.hidden = false;
            }
            if (indList) {
                indList.hidden = true;
                indList.innerHTML = "";
            }
            downloadModal.hidden = false;
            downloadModal.classList.add("is-open");
            return;
        }

        const entryDlBtn = event.target.closest("[data-entry-download-btn]");
        if (entryDlBtn) {
            const bunchUrl = entryDlBtn.getAttribute("data-bunch-url") || "";
            const count = Number(entryDlBtn.getAttribute("data-photo-count") || "1");
            const dateText = entryDlBtn.getAttribute("data-photo-date") || "";
            const cardEl = entryDlBtn.closest(".progress-history-card");
            const tileTriggers = cardEl
                ? Array.from(cardEl.querySelectorAll("[data-photo-download-trigger]"))
                : [];

            if (count <= 1 || !downloadModal) {
                const onlyUrl = tileTriggers[0]
                    ? tileTriggers[0].getAttribute("data-single-url") || bunchUrl
                    : bunchUrl;
                triggerDirectDownload(onlyUrl);
                return;
            }

            const subtitle = document.getElementById("download-modal-subtitle");
            const bunchLink = document.getElementById("download-bunch-link");
            const singleLink = document.getElementById("download-single-link");
            const indList = document.getElementById("download-individual-list");
            if (subtitle) {
                subtitle.textContent = `${dateText} has ${count} photos. Download all as a ZIP or pick a single photo below.`;
            }
            if (bunchLink) {
                bunchLink.href = bunchUrl;
                bunchLink.textContent = `Download All ${count} Photos (ZIP)`;
            }
            if (singleLink) {
                singleLink.hidden = true;
            }
            if (indList) {
                indList.innerHTML = tileTriggers
                    .map((btn, idx) => {
                        const sUrl = btn.getAttribute("data-single-url") || "#";
                        const sLabel = btn.getAttribute("data-photo-label") || `Photo ${idx + 1}`;
                        return `<a href="${escapeHtmlText(sUrl)}" class="btn btn-secondary btn-sm btn-block" data-track-download>Single: ${escapeHtmlText(sLabel)}</a>`;
                    })
                    .join("");
                indList.hidden = false;
            }
            downloadModal.hidden = false;
            downloadModal.classList.add("is-open");
            return;
        }

        if (event.target.closest("[data-track-download]")) {
            window.setTimeout(() => {
                refreshDownloadHistory();
                closeModal(downloadModal);
            }, 700);
        }

        const dlToggle = event.target.closest("[data-downloads-toggle]");
        if (dlToggle) {
            event.stopPropagation();
            const root = dlToggle.closest("[data-downloads-root]");
            const panel = root ? root.querySelector("[data-downloads-menu]") : null;
            if (!panel) return;
            const shouldOpen = !panel.classList.contains("is-open");
            closeAllUserMenus();
            closeAllDownloadMenus();
            if (shouldOpen) {
                panel.hidden = false;
                panel.classList.add("is-open");
                dlToggle.setAttribute("aria-expanded", "true");
                const badgeEl = root.querySelector("[data-downloads-badge]");
                const csrfInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
                const csrfToken = csrfInput ? csrfInput.value : "";
                if (badgeEl) {
                    badgeEl.hidden = true;
                    badgeEl.textContent = "0";
                }
                if (csrfToken) {
                    fetch("/progress/downloads/mark-seen/", {
                        method: "POST",
                        credentials: "same-origin",
                        headers: { "X-CSRFToken": csrfToken },
                    })
                        .then(() => refreshDownloadHistory())
                        .catch(() => refreshDownloadHistory());
                } else {
                    refreshDownloadHistory();
                }
            }
            return;
        }

        const toggle = event.target.closest("[data-user-menu-toggle]");
        if (toggle) {
            event.stopPropagation();
            const root = toggle.closest("[data-user-menu-root]");
            const panel = root ? root.querySelector("[data-user-menu]") : null;
            if (!panel) {
                return;
            }
            const shouldOpen = !panel.classList.contains("is-open");
            closeAllUserMenus();
            closeAllDownloadMenus();
            if (shouldOpen) {
                panel.hidden = false;
                panel.classList.add("is-open");
                toggle.setAttribute("aria-expanded", "true");
            }
            return;
        }

        if (!event.target.closest("[data-user-menu-root]")) {
            closeAllUserMenus();
        }
        if (!event.target.closest("[data-downloads-root]")) {
            closeAllDownloadMenus();
        }
    });

    document.querySelectorAll(".app-sidebar .sidebar-link").forEach((link) => {
        link.addEventListener("click", () => {
            if (window.matchMedia("(max-width: 860px)").matches) {
                document.querySelectorAll(".app-sidebar .sidebar-link.is-active").forEach((el) => {
                    el.classList.remove("is-active");
                });
                link.classList.add("is-active");
            }
            link.blur();
        });
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeModal(splitModal);
            closeModal(editWorkoutModal);
            closeModal(logVariationModal);
            closeModal(document.getElementById("progress-photo-lightbox"));
            closeModal(document.getElementById("bmi-reference-modal"));
            closeModal(document.getElementById("new-target-modal"));
            closeModal(document.getElementById("photo-download-modal"));
            closeModal(document.getElementById("pie-slice-dates-modal"));
            closeModal(document.getElementById("food-log-modal"));
            closeModal(document.getElementById("food-edit-modal"));
            closeModal(document.getElementById("food-delete-modal"));
            const openToggle = document.querySelector(
                '[data-user-menu-toggle][aria-expanded="true"], [data-downloads-toggle][aria-expanded="true"]'
            );
            closeAllUserMenus();
            closeAllDownloadMenus();
            if (openToggle) {
                openToggle.focus();
            }
        }
    });

    const formatCleanNum = (num, decimals = 1) => {
        const fixed = num.toFixed(decimals);
        return fixed.endsWith(".0") ? fixed.slice(0, -2) : fixed;
    };

    const cmToFtInText = (cm) => {
        const totalIn = Math.round(cm / 2.54);
        const ft = Math.floor(totalIn / 12);
        const inches = totalIn % 12;
        return `${ft}'${inches}"`;
    };

    const getBmiTier = (bmi) => {
        if (bmi < 18.5) return { key: "underweight", label: "Underweight" };
        if (bmi < 25) return { key: "normal", label: "Healthy Weight" };
        if (bmi < 30) return { key: "overweight", label: "Overweight" };
        return { key: "obese", label: "Obese" };
    };

    const getProgressBmiMetrics = () => {
        const bmiModal = document.getElementById("bmi-reference-modal");
        const startInput = document.querySelector("[data-plan-starting-weight]");
        const targetInput = document.querySelector("[data-plan-target-weight]");
        const heightInput = document.querySelector("[data-plan-height]");

        const rawHeight = heightInput
            ? heightInput.value
            : bmiModal
                ? bmiModal.getAttribute("data-height-cm") || ""
                : "";
        const rawCur = startInput
            ? startInput.value
            : bmiModal
                ? bmiModal.getAttribute("data-current-weight") || ""
                : "";
        const rawTarget = targetInput
            ? targetInput.value
            : bmiModal
                ? bmiModal.getAttribute("data-target-weight") || ""
                : "";

        return {
            heightCm: parseFloat(rawHeight),
            currentKg: parseFloat(rawCur),
            targetKg: parseFloat(rawTarget),
        };
    };

    window.__refreshBmiReferenceModal = () => {
        const bmiModal = document.getElementById("bmi-reference-modal");
        if (!bmiModal) {
            return;
        }
        const { heightCm, currentKg, targetKg } = getProgressBmiMetrics();
        const summaryEl = bmiModal.querySelector("[data-bmi-modal-summary]");
        const formulaExampleEl = bmiModal.querySelector("[data-bmi-formula-example]");
        const hasHeight = !Number.isNaN(heightCm) && heightCm >= 50 && heightCm <= 300;
        const hM = hasHeight ? heightCm / 100 : NaN;
        const hSq = hasHeight ? hM * hM : NaN;

        const curBmi =
            hasHeight && !Number.isNaN(currentKg) && currentKg > 0
                ? currentKg / hSq
                : NaN;
        const targetBmi =
            hasHeight && !Number.isNaN(targetKg) && targetKg > 0
                ? targetKg / hSq
                : NaN;

        const cells = {
            underweight: bmiModal.querySelector('[data-bmi-weight-cell="underweight"]'),
            normal: bmiModal.querySelector('[data-bmi-weight-cell="normal"]'),
            overweight: bmiModal.querySelector('[data-bmi-weight-cell="overweight"]'),
            obese: bmiModal.querySelector('[data-bmi-weight-cell="obese"]'),
        };

        if (hasHeight) {
            const uMax = formatCleanNum(18.5 * hSq);
            const nMax = formatCleanNum(24.9 * hSq);
            const owMin = formatCleanNum(25.0 * hSq);
            const owMax = formatCleanNum(29.9 * hSq);
            const obMin = formatCleanNum(30.0 * hSq);

            if (cells.underweight) cells.underweight.textContent = `Below ${uMax} kg`;
            if (cells.normal) cells.normal.textContent = `${uMax} – ${nMax} kg`;
            if (cells.overweight) cells.overweight.textContent = `${owMin} – ${owMax} kg`;
            if (cells.obese) cells.obese.textContent = `${obMin} kg & above`;

            if (summaryEl) {
                summaryEl.innerHTML = "";
                const addChip = (label, val, extraClass = "") => {
                    const chip = document.createElement("div");
                    chip.className = `bmi-summary-chip ${extraClass}`.trim();
                    const lSpan = document.createElement("span");
                    lSpan.className = "history-stat-label";
                    lSpan.textContent = label;
                    const vStrong = document.createElement("strong");
                    vStrong.textContent = val;
                    chip.appendChild(lSpan);
                    chip.appendChild(vStrong);
                    summaryEl.appendChild(chip);
                };

                addChip("Height", `${formatCleanNum(heightCm)} cm (${cmToFtInText(heightCm)})`);
                addChip("Healthy Weight Range", `${uMax} – ${nMax} kg`, "is-healthy");
                if (!Number.isNaN(curBmi)) {
                    addChip(
                        "Current BMI",
                        `${curBmi.toFixed(1)} (${getBmiTier(curBmi).label})`
                    );
                }
                if (!Number.isNaN(targetBmi)) {
                    addChip(
                        "Target BMI",
                        `${targetBmi.toFixed(1)} (${getBmiTier(targetBmi).label})`
                    );
                }
            }

            if (formulaExampleEl) {
                const sampleW = !Number.isNaN(currentKg) && currentKg > 0 ? currentKg : 63;
                const sampleBmi = (sampleW / hSq).toFixed(1);
                formulaExampleEl.innerHTML = `For ${formatCleanNum(heightCm)} cm (${cmToFtInText(heightCm)}): ${formatCleanNum(sampleW)} kg &divide; (${hM.toFixed(3)} m)&sup2; = <strong>${sampleBmi} BMI</strong> &bull; Healthy weight = <strong>${uMax} &ndash; ${nMax} kg</strong>`;
            }
        }

        const curTier = !Number.isNaN(curBmi) ? getBmiTier(curBmi).key : null;
        const targetTier = !Number.isNaN(targetBmi) ? getBmiTier(targetBmi).key : null;
        ["underweight", "normal", "overweight", "obese"].forEach((tierKey) => {
            const row = bmiModal.querySelector(`[data-bmi-row="${tierKey}"]`);
            const tagBox = bmiModal.querySelector(`[data-bmi-row-tags="${tierKey}"]`);
            if (row) {
                row.classList.toggle("is-active-tier", tierKey === curTier || tierKey === targetTier);
            }
            if (tagBox) {
                tagBox.innerHTML = "";
                if (tierKey === curTier) {
                    const b = document.createElement("span");
                    b.className = "bmi-tier-badge is-you";
                    b.textContent = "Current";
                    tagBox.appendChild(b);
                }
                if (tierKey === targetTier) {
                    const b = document.createElement("span");
                    b.className = "bmi-tier-badge is-target";
                    b.textContent = "Target";
                    tagBox.appendChild(b);
                }
            }
        });
    };

    // Progress Tracking plan frequency, Bulk/Cut goal BMI preview, unit toggle, date loader, and photo previews
    const progressPlanForm = document.querySelector("[data-progress-plan-form]");
    if (progressPlanForm) {
        const weeklyGroup = progressPlanForm.querySelector("[data-weekly-day-group]");
        const monthlyGroup = progressPlanForm.querySelector("[data-monthly-day-group]");
        const weeklyPreview = progressPlanForm.querySelector("[data-weekly-preview]");
        const freqRadios = progressPlanForm.querySelectorAll("[data-plan-frequency]");
        const weekdayRadios = progressPlanForm.querySelectorAll('input[name="weekly_day"]');
        const goalRadios = progressPlanForm.querySelectorAll("[data-goal-type-radio]");
        const startingWeightInput = progressPlanForm.querySelector("[data-plan-starting-weight]");
        const targetWeightInput = progressPlanForm.querySelector("[data-plan-target-weight]");
        const heightInput = progressPlanForm.querySelector("[data-plan-height]");
        const feetInput = progressPlanForm.querySelector("[data-height-feet]");
        const inchesInput = progressPlanForm.querySelector("[data-height-inches]");
        const ftInReadout = progressPlanForm.querySelector("[data-height-ftin-readout]");
        const bmiPreviewBox = progressPlanForm.querySelector("[data-plan-bmi-preview]");

        const formatWeightClean = (num) => formatCleanNum(Math.abs(num), 1);

        const syncFtInFromCm = () => {
            if (!heightInput || !feetInput || !inchesInput) return;
            const cm = parseFloat(heightInput.value);
            if (!Number.isNaN(cm) && cm >= 50 && cm <= 300) {
                const totalIn = Math.round(cm / 2.54);
                feetInput.value = String(Math.floor(totalIn / 12));
                inchesInput.value = String(totalIn % 12);
                if (ftInReadout) {
                    ftInReadout.textContent = `= ${cmToFtInText(cm)}`;
                }
            } else if (ftInReadout) {
                ftInReadout.textContent = "";
            }
        };

        const syncCmFromFtIn = () => {
            if (!heightInput || !feetInput || !inchesInput) return;
            const ft = parseFloat(feetInput.value);
            const inc = parseFloat(inchesInput.value || "0");
            if (!Number.isNaN(ft) && ft > 0) {
                const safeInc = Number.isNaN(inc) ? 0 : Math.min(11, Math.max(0, inc));
                const cm = (ft * 12 + safeInc) * 2.54;
                heightInput.value = cm.toFixed(1);
                if (ftInReadout) {
                    ftInReadout.textContent = `= ${cm.toFixed(1)} cm`;
                }
                syncGoalAndBmiPreview();
            }
        };

        if (feetInput) feetInput.addEventListener("input", syncCmFromFtIn);
        if (inchesInput) inchesInput.addEventListener("input", syncCmFromFtIn);

        const syncGoalAndBmiPreview = () => {
            const activeGoal = progressPlanForm.querySelector("[data-goal-type-radio]:checked");
            const goalType = activeGoal ? activeGoal.value : "bulk";
            progressPlanForm.querySelectorAll("[data-goal-type-card]").forEach((card) => {
                card.classList.toggle(
                    "is-selected",
                    card.getAttribute("data-goal-type-card") === goalType
                );
            });

            if (!bmiPreviewBox || !startingWeightInput || !targetWeightInput) {
                return;
            }
            const cur = parseFloat(startingWeightInput.value);
            const target = parseFloat(targetWeightInput.value);
            const height = heightInput ? parseFloat(heightInput.value) : NaN;
            const parts = [];

            if (!Number.isNaN(cur) && !Number.isNaN(target) && cur > 0 && target > 0) {
                if (goalType === "bulk") {
                    const diff = target - cur;
                    if (diff > 0) {
                        parts.push(`Goal: +${formatWeightClean(diff)} kg to gain`);
                    } else {
                        parts.push("For Bulk, Target Weight should exceed Current Weight");
                    }
                } else {
                    const diff = cur - target;
                    if (diff > 0) {
                        parts.push(`Goal: -${formatWeightClean(diff)} kg to lose`);
                    } else {
                        parts.push("For Cut, Target Weight should be below Current Weight");
                    }
                }
            }

            if (!Number.isNaN(height) && height >= 50) {
                const hM = height / 100;
                const hSq = hM * hM;
                const hMin = formatCleanNum(18.5 * hSq);
                const hMax = formatCleanNum(24.9 * hSq);
                if (!Number.isNaN(cur) && cur > 0) {
                    const curBmi = cur / hSq;
                    parts.push(`Current BMI: ${curBmi.toFixed(1)} (${getBmiTier(curBmi).label})`);
                }
                if (!Number.isNaN(target) && target > 0) {
                    const tBmi = target / hSq;
                    parts.push(`Target BMI: ${tBmi.toFixed(1)} (${getBmiTier(tBmi).label})`);
                }
                parts.push(
                    `Healthy weight for ${formatCleanNum(height)} cm (${cmToFtInText(height)}): ${hMin}–${hMax} kg`
                );
            }

            if (parts.length) {
                bmiPreviewBox.textContent = parts.join(" • ");
            } else {
                bmiPreviewBox.textContent =
                    "Enter your weight & height above to preview Current BMI, Target BMI & Healthy Weight Range.";
            }
        };

        goalRadios.forEach((radio) => {
            radio.addEventListener("change", syncGoalAndBmiPreview);
        });
        [startingWeightInput, targetWeightInput].forEach((el) => {
            if (el) {
                el.addEventListener("input", syncGoalAndBmiPreview);
            }
        });
        if (heightInput) {
            heightInput.addEventListener("input", () => {
                syncFtInFromCm();
                syncGoalAndBmiPreview();
            });
            syncFtInFromCm();
        }

        const syncPlanVisibility = () => {
            const active = progressPlanForm.querySelector("[data-plan-frequency]:checked");
            const freq = active ? active.value : "weekly";
            progressPlanForm.querySelectorAll("[data-plan-frequency-card]").forEach((card) => {
                card.classList.toggle(
                    "is-selected",
                    card.getAttribute("data-plan-frequency-card") === freq
                );
            });
            if (weeklyGroup) {
                weeklyGroup.hidden = freq !== "weekly";
            }
            if (monthlyGroup) {
                monthlyGroup.hidden = freq !== "monthly";
            }
        };

        freqRadios.forEach((radio) => {
            radio.addEventListener("change", syncPlanVisibility);
        });

        weekdayRadios.forEach((radio) => {
            radio.addEventListener("change", () => {
                progressPlanForm.querySelectorAll("[data-weekly-day-pill]").forEach((pill) => {
                    pill.classList.remove("is-selected");
                });
                const parentPill = radio.closest("[data-weekly-day-pill]");
                if (parentPill) {
                    parentPill.classList.add("is-selected");
                }
                if (weeklyPreview) {
                    const dayName = radio.getAttribute("data-day-name") || "Saturday";
                    weeklyPreview.textContent = `Every ${dayName}`;
                }
            });
        });

        syncPlanVisibility();
        syncGoalAndBmiPreview();
    }

    const progressDatePicker = document.querySelector("[data-progress-date-picker]");
    const progressHiddenDate = document.getElementById("progress-form-date-hidden");

    const useLastHeightCheckbox = document.querySelector("[data-use-last-height]");
    const progressHeightInput = document.getElementById("progress-height-input");
    if (useLastHeightCheckbox && progressHeightInput) {
        const lastHeightVal = useLastHeightCheckbox.getAttribute("data-last-height") || "";
        let prevManualHeight = progressHeightInput.value;

        useLastHeightCheckbox.addEventListener("change", () => {
            if (useLastHeightCheckbox.checked) {
                prevManualHeight = progressHeightInput.value;
                progressHeightInput.value = lastHeightVal;
            } else {
                progressHeightInput.value = prevManualHeight === lastHeightVal ? "" : prevManualHeight;
            }
        });

        progressHeightInput.addEventListener("input", () => {
            const currentVal = progressHeightInput.value.trim();
            if (currentVal !== lastHeightVal) {
                useLastHeightCheckbox.checked = false;
            }
        });
    }
    if (progressDatePicker) {
        progressDatePicker.addEventListener("change", () => {
            const chosenDate = progressDatePicker.value;
            if (progressHiddenDate && chosenDate) {
                progressHiddenDate.value = chosenDate;
            }
            const baseUrl = progressDatePicker.getAttribute("data-base-url");
            const viewMode = progressDatePicker.getAttribute("data-view-mode") || "all";
            if (baseUrl && chosenDate) {
                const params = new URLSearchParams({ date: chosenDate });
                if (viewMode && viewMode !== "all") {
                    params.set("view", viewMode);
                }
                window.location.href = `${baseUrl}?${params.toString()}#checkin-form`;
            }
        });
    }

    const unitSelect = document.querySelector("[data-measurement-unit-select]");
    if (unitSelect) {
        const placeholderMap = {
            in: {
                chest_size: "e.g. 40",
                biceps_size: "e.g. 15",
                waist_size: "e.g. 32",
                thigh_size: "e.g. 23",
                calf_size: "e.g. 15",
            },
            cm: {
                chest_size: "e.g. 102",
                biceps_size: "e.g. 38",
                waist_size: "e.g. 81",
                thigh_size: "e.g. 58",
                calf_size: "e.g. 38",
            },
        };
        unitSelect.addEventListener("change", () => {
            const unit = unitSelect.value === "cm" ? "cm" : "in";
            document.querySelectorAll("[data-unit-badge]").forEach((badge) => {
                badge.textContent = unit;
            });
            const placeholders = placeholderMap[unit];
            Object.entries(placeholders).forEach(([fieldName, placeholderText]) => {
                const fieldEl = document.getElementById(`id-${fieldName}`);
                if (fieldEl) {
                    fieldEl.placeholder = placeholderText;
                }
            });
        });
    }

    const photoInput = document.querySelector("[data-photo-file-input]");
    const photoPreviewList = document.querySelector("[data-photo-preview-list]");
    let previewObjectUrls = [];
    let selectedPhotoFiles = [];

    if (photoInput && photoPreviewList) {
        const syncPhotoInputFiles = () => {
            if (typeof DataTransfer !== "undefined") {
                const dt = new DataTransfer();
                selectedPhotoFiles.forEach((file) => dt.items.add(file));
                photoInput.files = dt.files;
            } else if (!selectedPhotoFiles.length) {
                photoInput.value = "";
            }
        };

        const renderPhotoPreviews = () => {
            previewObjectUrls.forEach((url) => URL.revokeObjectURL(url));
            previewObjectUrls = [];
            photoPreviewList.innerHTML = "";

            if (!selectedPhotoFiles.length) {
                photoPreviewList.hidden = true;
                return;
            }

            photoPreviewList.hidden = false;
            selectedPhotoFiles.slice(0, 6).forEach((file, idx) => {
                const objUrl = URL.createObjectURL(file);
                previewObjectUrls.push(objUrl);

                const item = document.createElement("div");
                item.className = "selected-photo-preview-item";

                const removeBtn = document.createElement("button");
                removeBtn.type = "button";
                removeBtn.className = "selected-photo-remove-btn";
                removeBtn.setAttribute("data-remove-selected-photo", String(idx));
                removeBtn.setAttribute("aria-label", `Remove ${file.name}`);
                removeBtn.title = "Remove picture";
                removeBtn.innerHTML = "&times;";

                const img = document.createElement("img");
                img.src = objUrl;
                img.alt = file.name;
                img.className = "selected-photo-thumb";

                const label = document.createElement("span");
                label.className = "selected-photo-name";
                const kb = Math.max(1, Math.round(file.size / 1024));
                label.textContent = `${file.name} (${kb} KB)`;

                item.appendChild(removeBtn);
                item.appendChild(img);
                item.appendChild(label);
                photoPreviewList.appendChild(item);
            });
        };

        photoInput.addEventListener("change", () => {
            selectedPhotoFiles = Array.from(photoInput.files || []).slice(0, 6);
            syncPhotoInputFiles();
            renderPhotoPreviews();
        });

        photoPreviewList.addEventListener("click", (ev) => {
            const removeBtn = ev.target.closest("[data-remove-selected-photo]");
            if (!removeBtn) return;
            const idx = Number(removeBtn.getAttribute("data-remove-selected-photo"));
            if (!Number.isInteger(idx) || idx < 0 || idx >= selectedPhotoFiles.length) return;
            selectedPhotoFiles.splice(idx, 1);
            syncPhotoInputFiles();
            renderPhotoPreviews();
        });
    }

    const authForms = document.querySelectorAll("[data-auth-form], [data-progress-entry-form]");
    authForms.forEach((form) => {
        form.addEventListener("submit", () => {
            if (!form.checkValidity()) {
                return;
            }
            const submitBtn = form.querySelector('button[type="submit"]');
            if (!submitBtn || submitBtn.disabled) {
                return;
            }
            const loadingText = submitBtn.getAttribute("data-submit-label");
            if (loadingText) {
                submitBtn.textContent = loadingText;
            }
            submitBtn.disabled = true;
        });
    });

    // Diet Tracker Food Library search, category, Veg-only, Needs-Details filter & delete confirm
    const dietFileInput = document.querySelector("[data-diet-file-input]");
    const dietFileLabel = document.querySelector("[data-diet-file-label]");
    if (dietFileInput && dietFileLabel) {
        dietFileInput.addEventListener("change", () => {
            const file = dietFileInput.files && dietFileInput.files[0];
            dietFileLabel.textContent = file ? file.name : "Choose PNG, JPG or PDF";
        });
    }

    const foodDeleteModal = document.getElementById("food-delete-modal");
    const confirmFoodDeleteBtn = document.getElementById("confirm-food-delete-btn");
    let pendingDeleteFoodForm = null;
    document.querySelectorAll("[data-delete-food-form]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (form.dataset.confirmedDelete === "1" || !foodDeleteModal) {
                return;
            }
            event.preventDefault();
            pendingDeleteFoodForm = form;
            const foodName = form.getAttribute("data-food-name") || "this food item";
            const subtitle = document.getElementById("food-delete-modal-subtitle");
            if (subtitle) {
                subtitle.textContent = `Delete "${foodName}" from your food library?`;
            }
            foodDeleteModal.hidden = false;
            foodDeleteModal.classList.add("is-open");
            if (confirmFoodDeleteBtn) confirmFoodDeleteBtn.focus();
        });
    });
    if (confirmFoodDeleteBtn) {
        confirmFoodDeleteBtn.addEventListener("click", () => {
            if (!pendingDeleteFoodForm) return;
            const targetForm = pendingDeleteFoodForm;
            pendingDeleteFoodForm = null;
            targetForm.dataset.confirmedDelete = "1";
            closeModal(foodDeleteModal);
            targetForm.submit();
        });
    }

    const foodGrid = document.querySelector("[data-food-grid]");
    if (foodGrid) {
        const searchInput = document.querySelector("[data-food-search]");
        const vegToggle = document.querySelector("[data-food-veg-only]");
        const needsDataToggle = document.querySelector("[data-food-needs-data]");
        const emptyMsg = document.querySelector("[data-food-empty-msg]");
        let activeFoodCat = "all";

        const filterFoods = () => {
            const q = ((searchInput && searchInput.value) || "").trim().toLowerCase();
            const vegOnly = Boolean(vegToggle && vegToggle.checked);
            const needsOnly = Boolean(needsDataToggle && needsDataToggle.checked);
            let visibleCount = 0;

            foodGrid.querySelectorAll("[data-food-item-wrap]").forEach((wrap) => {
                const cat = wrap.getAttribute("data-category") || "";
                const isVeg = wrap.getAttribute("data-is-veg") === "1";
                const needsData = wrap.getAttribute("data-needs-data") === "1";
                const hay = wrap.getAttribute("data-search") || "";
                const matchCat = activeFoodCat === "all" || cat === activeFoodCat;
                const matchVeg = !vegOnly || isVeg;
                const matchNeeds = !needsOnly || needsData;
                const matchQ = !q || hay.includes(q);
                const show = matchCat && matchVeg && matchNeeds && matchQ;
                wrap.hidden = !show;
                if (show) visibleCount += 1;
            });

            if (emptyMsg) {
                emptyMsg.hidden = visibleCount > 0;
            }
        };

        if (searchInput) searchInput.addEventListener("input", filterFoods);
        if (vegToggle) vegToggle.addEventListener("change", filterFoods);
        if (needsDataToggle) needsDataToggle.addEventListener("change", filterFoods);
        document.querySelectorAll("[data-food-cat-tab]").forEach((tab) => {
            tab.addEventListener("click", () => {
                activeFoodCat = tab.getAttribute("data-food-cat-tab") || "all";
                document.querySelectorAll("[data-food-cat-tab]").forEach((t) => {
                    t.classList.toggle("is-active", t === tab);
                });
                filterFoods();
            });
        });
    }

    // Analytics Canvas Charts (zero-CDN, HiDPI responsive charts)
    const analyticsPayloadEl = document.getElementById("analytics-chart-data");
    if (analyticsPayloadEl) {
        let analyticsData = {};
        try {
            analyticsData = JSON.parse(analyticsPayloadEl.textContent);
        } catch (err) {
            analyticsData = {};
        }

        const chartHoverTargets = new WeakMap();
        let weightChartMode = "weight";
        let splitChartMode = "category";
        let pieChartMode = "category";
        let nutritionChartMode = "kcal";
        let varChartMode = "max_weight";
        let selectedVarKey = analyticsData.default_variation_key || "";

        const prepareHiDpiCanvas = (canvas, cssHeight) => {
            const rect = canvas.getBoundingClientRect();
            const width = Math.max(260, Math.round(rect.width));
            if (!width || canvas.offsetParent === null) {
                return null;
            }
            const dpr = Math.min(2, window.devicePixelRatio || 1);
            canvas.width = Math.round(width * dpr);
            canvas.height = Math.round(cssHeight * dpr);
            canvas.style.height = `${cssHeight}px`;
            const ctx = canvas.getContext("2d");
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, width, cssHeight);
            return { ctx, width, height: cssHeight };
        };

        const bindCanvasTooltip = (canvas, tooltipEl) => {
            if (!canvas || !tooltipEl || canvas.dataset.tooltipBound === "1") {
                return;
            }
            canvas.dataset.tooltipBound = "1";
            canvas.addEventListener("mousemove", (ev) => {
                const state = chartHoverTargets.get(canvas);
                if (!state || !state.points.length) {
                    tooltipEl.hidden = true;
                    return;
                }
                const rect = canvas.getBoundingClientRect();
                const mx = ev.clientX - rect.left;
                const my = ev.clientY - rect.top;
                let nearest = null;
                let minDist = Infinity;
                state.points.forEach((pt) => {
                    const dist = state.axis === "y" ? Math.abs(my - pt.y) : Math.abs(mx - pt.x);
                    if (dist < minDist) {
                        minDist = dist;
                        nearest = pt;
                    }
                });
                if (!nearest || minDist > 42) {
                    tooltipEl.hidden = true;
                    return;
                }
                tooltipEl.innerHTML = nearest.html;
                tooltipEl.hidden = false;
                const left = Math.min(
                    Math.max(8, nearest.x + 12),
                    Math.max(8, rect.width - tooltipEl.offsetWidth - 8)
                );
                const top = Math.max(8, nearest.y - tooltipEl.offsetHeight - 10);
                tooltipEl.style.left = `${left}px`;
                tooltipEl.style.top = `${top}px`;
            });
            canvas.addEventListener("mouseleave", () => {
                tooltipEl.hidden = true;
            });
        };

        const getChartPalette = () => {
            const dark =
                getComputedStyle(document.documentElement)
                    .getPropertyValue("--gympal-dark")
                    .trim() === "1";
            return {
                grid: dark ? "rgba(255, 255, 255, 0.08)" : "rgba(100, 124, 168, 0.14)",
                label: dark ? "#a1a1aa" : "#52607a",
                ink: dark ? "#f4f4f5" : "#0f172a",
                ink2: dark ? "#d4d4d8" : "#334155",
                ink3: dark ? "#a1a1aa" : "#475569",
                donutBg: dark ? "#1f1f1f" : "#ffffff",
                donutSep: dark ? "#1f1f1f" : "#ffffff",
                barTrack: dark ? "rgba(255, 255, 255, 0.08)" : "rgba(59, 130, 246, 0.1)",
                goalBlue: dark ? "rgba(147, 197, 253, 0.78)" : "rgba(37, 99, 235, 0.72)",
                goalBlueText: dark ? "#93c5fd" : "#1d4ed8",
                goalProt: dark ? "rgba(52, 211, 153, 0.8)" : "rgba(15, 138, 95, 0.75)",
                goalProtText: dark ? "#34d399" : "#0b6e4b",
                goalCal: dark ? "rgba(167, 139, 250, 0.8)" : "rgba(109, 92, 231, 0.75)",
                goalCalText: dark ? "#c4b5fd" : "#4f3fc7",
                gymCenter: dark ? "#34d399" : "#059669",
                calCenter: dark ? "#c4b5fd" : "#5b4bc4",
                protCenter: dark ? "#34d399" : "#0f8a5f",
            };
        };

        const cp = getChartPalette();

        const drawMultiLineChart = ({
            canvas,
            tooltipEl,
            labels,
            seriesList,
            referenceLine,
            heightCss = 250,
            unitSuffix = "",
        }) => {
            if (!canvas || !labels.length) return;
            const setup = prepareHiDpiCanvas(canvas, heightCss);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const pad = { top: 18, right: 18, bottom: 32, left: 48 };
            const plotW = width - pad.left - pad.right;
            const plotH = height - pad.top - pad.bottom;

            const allVals = [];
            seriesList.forEach((s) => {
                s.values.forEach((v) => {
                    if (v !== null && v !== undefined && !Number.isNaN(v)) {
                        allVals.push(v);
                    }
                });
            });
            if (referenceLine && referenceLine.value !== null && referenceLine.value !== undefined) {
                allVals.push(referenceLine.value);
            }
            if (!allVals.length) return;

            let minV = Math.min(...allVals);
            let maxV = Math.max(...allVals);
            if (minV === maxV) {
                minV -= 2;
                maxV += 2;
            } else {
                const margin = (maxV - minV) * 0.14;
                minV -= margin;
                maxV += margin;
            }

            const yFor = (val) =>
                pad.top + plotH - ((val - minV) / (maxV - minV || 1)) * plotH;
            const xFor = (idx) =>
                labels.length === 1
                    ? pad.left + plotW / 2
                    : pad.left + (idx / (labels.length - 1)) * plotW;

            ctx.font = '600 11px "Plus Jakarta Sans", system-ui, -apple-system, sans-serif';
            ctx.textBaseline = "middle";

            for (let g = 0; g <= 4; g += 1) {
                const gy = pad.top + (g / 4) * plotH;
                const gVal = maxV - (g / 4) * (maxV - minV);
                ctx.strokeStyle = cp.grid;
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = cp.label;
                ctx.textAlign = "right";
                ctx.fillText(gVal.toFixed(1).replace(/\.0$/, ""), pad.left - 8, gy);
            }

            const labelStep = Math.max(1, Math.ceil(labels.length / 6));
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            labels.forEach((lbl, idx) => {
                if (idx % labelStep === 0 || idx === labels.length - 1) {
                    ctx.fillStyle = cp.label;
                    ctx.fillText(lbl, xFor(idx), pad.top + plotH + 9);
                }
            });

            if (referenceLine && referenceLine.value !== null && referenceLine.value !== undefined) {
                const ry = yFor(referenceLine.value);
                ctx.save();
                ctx.setLineDash([6, 5]);
                ctx.strokeStyle = cp.goalBlue;
                ctx.lineWidth = 1.4;
                ctx.beginPath();
                ctx.moveTo(pad.left, ry);
                ctx.lineTo(pad.left + plotW, ry);
                ctx.stroke();
                ctx.fillStyle = cp.goalBlueText;
                ctx.textAlign = "right";
                ctx.textBaseline = "bottom";
                ctx.fillText(referenceLine.label, pad.left + plotW, ry - 4);
                ctx.restore();
            }

            seriesList.forEach((series, sIdx) => {
                const validCoords = [];
                series.values.forEach((val, idx) => {
                    if (val !== null && val !== undefined && !Number.isNaN(val)) {
                        validCoords.push({ x: xFor(idx), y: yFor(val), val, idx });
                    }
                });
                if (!validCoords.length) return;

                if (series.fillArea && validCoords.length >= 2) {
                    const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
                    grad.addColorStop(0, series.fillColor || "rgba(37, 99, 235, 0.14)");
                    grad.addColorStop(1, "rgba(37, 99, 235, 0.0)");
                    ctx.fillStyle = grad;
                    ctx.beginPath();
                    ctx.moveTo(validCoords[0].x, pad.top + plotH);
                    validCoords.forEach((p) => ctx.lineTo(p.x, p.y));
                    ctx.lineTo(validCoords[validCoords.length - 1].x, pad.top + plotH);
                    ctx.closePath();
                    ctx.fill();
                }

                ctx.strokeStyle = series.color;
                ctx.lineWidth = 2.5;
                ctx.lineJoin = "round";
                ctx.lineCap = "round";
                ctx.beginPath();
                validCoords.forEach((p, idx) => {
                    if (idx === 0) ctx.moveTo(p.x, p.y);
                    else ctx.lineTo(p.x, p.y);
                });
                ctx.stroke();

                validCoords.forEach((p) => {
                    ctx.fillStyle = cp.donutBg;
                    ctx.beginPath();
                    ctx.arc(p.x, p.y, 4.5, 0, Math.PI * 2);
                    ctx.fill();
                    ctx.strokeStyle = series.color;
                    ctx.lineWidth = 2;
                    ctx.stroke();
                });

                if (sIdx === 0 && !series.disableDefaultPoints) {
                    const hoverPts = labels.map((lbl, idx) => {
                        const rows = [];
                        let anchorY = pad.top + plotH / 2;
                        seriesList.forEach((sr) => {
                            const val = sr.values[idx];
                            if (val !== null && val !== undefined) {
                                anchorY = yFor(val);
                                rows.push(
                                    `<span style="color:${sr.color};font-weight:700;">${sr.name}:</span> ${val}${unitSuffix}`
                                );
                            }
                        });
                        const extra = series.extraTooltip ? series.extraTooltip(idx) : "";
                        return {
                            x: xFor(idx),
                            y: anchorY,
                            html: `<strong>${lbl}</strong><br>${rows.join("<br>")}${extra ? `<br>${extra}` : ""}`,
                        };
                    });
                    chartHoverTargets.set(canvas, { axis: "x", points: hoverPts });
                    bindCanvasTooltip(canvas, tooltipEl);
                }
            });
        };

        const drawVerticalBarChart = ({ canvas, tooltipEl, items, heightCss = 250 }) => {
            if (!canvas || !items.length) return;
            const setup = prepareHiDpiCanvas(canvas, heightCss);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const pad = { top: 18, right: 16, bottom: 32, left: 54 };
            const plotW = width - pad.left - pad.right;
            const plotH = height - pad.top - pad.bottom;
            const maxVal = Math.max(10, ...items.map((it) => it.value)) * 1.15;

            ctx.font = '600 11px "Plus Jakarta Sans", system-ui, -apple-system, sans-serif';
            for (let g = 0; g <= 4; g += 1) {
                const gy = pad.top + (g / 4) * plotH;
                const gVal = maxVal * (1 - g / 4);
                ctx.strokeStyle = cp.grid;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = cp.label;
                ctx.textAlign = "right";
                ctx.textBaseline = "middle";
                ctx.fillText(Math.round(gVal).toLocaleString(), pad.left - 8, gy);
            }

            const slotW = plotW / items.length;
            const barW = Math.min(44, Math.max(10, slotW * 0.56));
            const labelStep = Math.max(1, Math.ceil(items.length / 7));
            const hoverPts = [];

            items.forEach((it, idx) => {
                const barH = Math.max(4, (it.value / maxVal) * plotH);
                const x = pad.left + idx * slotW + (slotW - barW) / 2;
                const y = pad.top + plotH - barH;
                const grad = ctx.createLinearGradient(0, y, 0, pad.top + plotH);
                grad.addColorStop(0, "#60a5fa");
                grad.addColorStop(0.55, "rgba(37, 99, 235, 0.88)");
                grad.addColorStop(1, "rgba(124, 99, 230, 0.72)");
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.roundRect ? ctx.roundRect(x, y, barW, barH, [7, 7, 0, 0]) : ctx.rect(x, y, barW, barH);
                ctx.fill();

                if (idx % labelStep === 0 || idx === items.length - 1) {
                    ctx.fillStyle = cp.label;
                    ctx.textAlign = "center";
                    ctx.textBaseline = "top";
                    ctx.fillText(it.label, x + barW / 2, pad.top + plotH + 9);
                }

                hoverPts.push({
                    x: x + barW / 2,
                    y,
                    html: it.tooltipHtml,
                });
            });

            chartHoverTargets.set(canvas, { axis: "x", points: hoverPts });
            bindCanvasTooltip(canvas, tooltipEl);
        };

        const drawHorizontalBarChart = ({ canvas, tooltipEl, items, heightCss = 250, valueUnit = "kg" }) => {
            if (!canvas || !items.length) return;
            const dynamicH = Math.max(heightCss, items.length * 36 + 24);
            const setup = prepareHiDpiCanvas(canvas, dynamicH);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const pad = { top: 10, right: 70, bottom: 10, left: 122 };
            const plotW = Math.max(90, width - pad.left - pad.right);
            const rowH = (height - pad.top - pad.bottom) / items.length;
            const barH = Math.min(22, Math.max(12, rowH * 0.56));
            const maxVal = Math.max(10, ...items.map((it) => it.value));
            const colors = ["#2563eb", "#7c63e6", "#0ea5e9", "#10b981", "#8b5cf6", "#3b82f6", "#6366f1", "#14b8a6"];
            const hoverPts = [];

            ctx.font = '600 11.5px "Plus Jakarta Sans", system-ui, -apple-system, sans-serif';
            items.forEach((it, idx) => {
                const cy = pad.top + idx * rowH + rowH / 2;
                const y = cy - barH / 2;
                const fillW = Math.max(6, (it.value / maxVal) * plotW);

                ctx.fillStyle = cp.ink2;
                ctx.textAlign = "right";
                ctx.textBaseline = "middle";
                ctx.fillText(it.label.slice(0, 16), pad.left - 10, cy);

                ctx.fillStyle = cp.barTrack;
                ctx.fillRect(pad.left, y, plotW, barH);

                ctx.fillStyle = colors[idx % colors.length];
                ctx.beginPath();
                ctx.roundRect ? ctx.roundRect(pad.left, y, fillW, barH, 6) : ctx.rect(pad.left, y, fillW, barH);
                ctx.fill();

                ctx.fillStyle = cp.ink;
                ctx.textAlign = "left";
                const valLabel = it.displayLabel || `${Math.round(it.value).toLocaleString()} ${valueUnit}`;
                ctx.fillText(valLabel, pad.left + plotW + 8, cy);

                hoverPts.push({
                    x: pad.left + fillW,
                    y: cy,
                    html: it.tooltipHtml,
                });
            });

            chartHoverTargets.set(canvas, { axis: "y", points: hoverPts });
            bindCanvasTooltip(canvas, tooltipEl);
        };

        const renderWeightChart = () => {
            const canvas = document.getElementById("analytics-weight-chart");
            const tooltip = document.getElementById("tooltip-weight-chart");
            const series = analyticsData.weight_series || [];
            if (!canvas || !series.length) return;

            const isBmi = weightChartMode === "bmi";
            drawMultiLineChart({
                canvas,
                tooltipEl: tooltip,
                labels: series.map((p) => p.label),
                unitSuffix: isBmi ? " BMI" : " kg",
                referenceLine:
                    !isBmi && analyticsData.target_weight
                        ? { value: analyticsData.target_weight, label: `Target: ${analyticsData.target_weight} kg` }
                        : null,
                seriesList: [
                    {
                        name: isBmi ? "BMI" : "Weight",
                        color: isBmi ? "#7c63e6" : "#2563eb",
                        fillColor: isBmi ? "rgba(124, 99, 230, 0.14)" : "rgba(37, 99, 235, 0.14)",
                        fillArea: true,
                        values: series.map((p) => (isBmi ? p.bmi : p.weight)),
                        extraTooltip: (idx) => {
                            const pt = series[idx];
                            const extras = [];
                            if (!isBmi && pt.bmi !== null) extras.push(`BMI: ${pt.bmi}`);
                            if (isBmi) extras.push(`Weight: ${pt.weight} kg`);
                            if (pt.delta !== null) {
                                const s = pt.delta > 0 ? `+${pt.delta}` : `${pt.delta}`;
                                extras.push(`Change: ${s} kg`);
                            }
                            return extras.join(" • ");
                        },
                    },
                ],
            });
        };

        const renderMeasurementsChart = () => {
            const canvas = document.getElementById("analytics-measurements-chart");
            const tooltip = document.getElementById("tooltip-measurements-chart");
            const points = analyticsData.measurement_points || [];
            if (!canvas || !points.length) return;

            const palette = {
                chest_size: { label: "Chest", color: "#2563eb" },
                biceps_size: { label: "Biceps", color: "#7c63e6" },
                waist_size: { label: "Waist", color: "#e11d48" },
                thigh_size: { label: "Thigh", color: "#0ea5e9" },
                calf_size: { label: "Calf", color: "#10b981" },
            };
            const checkedFields = Array.from(
                document.querySelectorAll("[data-meas-legend] input:checked")
            ).map((cb) => cb.value);

            const seriesList = checkedFields
                .filter((field) => palette[field])
                .map((field) => ({
                    name: palette[field].label,
                    color: palette[field].color,
                    fillArea: false,
                    values: points.map((pt) =>
                        pt.values[field] !== undefined ? pt.values[field] : null
                    ),
                }));

            if (!seriesList.length) {
                prepareHiDpiCanvas(canvas, 225);
                return;
            }
            drawMultiLineChart({
                canvas,
                tooltipEl: tooltip,
                labels: points.map((p) => p.label),
                seriesList,
                heightCss: 225,
                unitSuffix: ` ${points[points.length - 1].unit || "in"}`,
            });
        };

        const renderDayChart = () => {
            const canvas = document.getElementById("analytics-day-chart");
            const tooltip = document.getElementById("tooltip-day-chart");
            const days = analyticsData.day_series || [];
            if (!canvas || !days.length) return;

            const cardioOnly = days.every((d) => d.volume === 0 && d.cardio_minutes > 0);
            drawVerticalBarChart({
                canvas,
                tooltipEl: tooltip,
                items: days.map((d) => {
                    const cardioNote = d.cardio_minutes > 0 ? ` &bull; ${d.cardio_minutes} min cardio` : "";
                    return {
                        label: d.label,
                        value: cardioOnly ? d.cardio_minutes : d.volume,
                        tooltipHtml: cardioOnly
                            ? `<strong>${d.label}</strong> (${d.split_label})<br>${d.cardio_minutes} min cardio`
                            : `<strong>${d.label}</strong> (${d.split_label})<br>${Math.round(d.volume).toLocaleString()} kg &bull; ${d.sets} sets &bull; ${d.reps} reps${cardioNote}`,
                    };
                }),
            });
        };

        const renderSplitChart = () => {
            const canvas = document.getElementById("analytics-split-chart");
            const tooltip = document.getElementById("tooltip-split-chart");
            const rows =
                splitChartMode === "movement"
                    ? analyticsData.movement_breakdown || []
                    : analyticsData.category_breakdown || [];
            if (!canvas || !rows.length) return;

            const cardioOnly = rows.every((r) => r.volume === 0 && r.cardio_minutes > 0);
            drawHorizontalBarChart({
                canvas,
                tooltipEl: tooltip,
                valueUnit: cardioOnly ? "min" : "kg",
                items: rows.map((r) => {
                    const hasCardioOnly = r.volume === 0 && r.cardio_minutes > 0;
                    const displayLabel = hasCardioOnly ? `${r.cardio_minutes} min` : `${Math.round(r.volume).toLocaleString()} kg`;
                    const cardioPart = r.cardio_minutes > 0 ? ` &bull; ${r.cardio_minutes} min cardio` : "";
                    return {
                        label: r.label,
                        value: cardioOnly ? r.cardio_minutes : r.volume,
                        displayLabel,
                        tooltipHtml: hasCardioOnly
                            ? `<strong>${r.label}</strong><br>${r.cardio_minutes} min cardio`
                            : `<strong>${r.label}</strong><br>${r.volume_display} kg (${r.share_pct}%) &bull; ${r.sets} sets${cardioPart}`,
                    };
                }),
            });
        };

        const renderVariationChart = () => {
            const canvas = document.getElementById("analytics-variation-chart");
            const tooltip = document.getElementById("tooltip-variation-chart");
            const modeSwitch = document.getElementById("analytics-var-mode-switch");
            const varMap = analyticsData.variation_series_map || {};
            const points = varMap[selectedVarKey] || [];
            if (!canvas || !points.length) return;

            const unit = points[0].unit || "kg";
            if (modeSwitch) {
                modeSwitch.hidden = unit !== "kg";
            }

            if (unit === "min") {
                drawMultiLineChart({
                    canvas,
                    tooltipEl: tooltip,
                    labels: points.map((p) => p.label),
                    heightCss: 260,
                    unitSuffix: " min",
                    seriesList: [
                        {
                            name: "Duration",
                            color: "#7c63e6",
                            fillColor: "rgba(124, 99, 230, 0.14)",
                            fillArea: true,
                            values: points.map((p) => p.duration_minutes),
                            extraTooltip: (idx) => `Cardio Session: ${points[idx].duration_minutes} min`,
                        },
                    ],
                });
                return;
            }

            if (unit === "reps") {
                drawMultiLineChart({
                    canvas,
                    tooltipEl: tooltip,
                    labels: points.map((p) => p.label),
                    heightCss: 260,
                    unitSuffix: " reps",
                    seriesList: [
                        {
                            name: "Total Reps",
                            color: "#2563eb",
                            fillColor: "rgba(37, 99, 235, 0.14)",
                            fillArea: true,
                            values: points.map((p) => p.reps),
                            extraTooltip: (idx) => `${points[idx].sets} sets &bull; ${points[idx].reps} total reps`,
                        },
                    ],
                });
                return;
            }

            const isVol = varChartMode === "volume";
            drawMultiLineChart({
                canvas,
                tooltipEl: tooltip,
                labels: points.map((p) => p.label),
                heightCss: 260,
                unitSuffix: " kg",
                seriesList: [
                    {
                        name: isVol ? "Session Volume" : "Top Weight",
                        color: isVol ? "#7c63e6" : "#2563eb",
                        fillColor: isVol ? "rgba(124, 99, 230, 0.14)" : "rgba(37, 99, 235, 0.14)",
                        fillArea: true,
                        values: points.map((p) => (isVol ? p.volume : p.max_weight)),
                        extraTooltip: (idx) => {
                            const pt = points[idx];
                            return `Top: ${pt.max_weight} kg &bull; Vol: ${Math.round(pt.volume).toLocaleString()} kg &bull; ${pt.sets} sets (${pt.reps} reps)`;
                        },
                    },
                ],
            });
        };

        const renderWaterChart = () => {
            const canvas = document.getElementById("analytics-water-chart");
            const tooltip = document.getElementById("tooltip-water-chart");
            const days = analyticsData.water_day_series || [];
            if (!canvas || !days.length) return;

            const goalLiters = Number(analyticsData.water_goal_liters || 0);
            const setup = prepareHiDpiCanvas(canvas, 240);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const pad = { top: 20, right: 18, bottom: 32, left: 48 };
            const plotW = width - pad.left - pad.right;
            const plotH = height - pad.top - pad.bottom;
            const maxVal = Math.max(goalLiters || 1, ...days.map((d) => d.liters)) * 1.18;

            ctx.font = '600 11px "Plus Jakarta Sans", system-ui, -apple-system, sans-serif';
            for (let g = 0; g <= 4; g += 1) {
                const gy = pad.top + (g / 4) * plotH;
                const gVal = maxVal * (1 - g / 4);
                ctx.strokeStyle = cp.grid;
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = cp.label;
                ctx.textAlign = "right";
                ctx.textBaseline = "middle";
                ctx.fillText(`${gVal.toFixed(1).replace(/\.0$/, "")}L`, pad.left - 8, gy);
            }

            if (goalLiters > 0) {
                const gy = pad.top + plotH - (goalLiters / maxVal) * plotH;
                ctx.save();
                ctx.setLineDash([6, 5]);
                ctx.strokeStyle = cp.goalBlue;
                ctx.lineWidth = 1.4;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = cp.goalBlueText;
                ctx.textAlign = "right";
                ctx.textBaseline = "bottom";
                ctx.fillText(`Goal: ${goalLiters} L`, pad.left + plotW, gy - 4);
                ctx.restore();
            }

            const slotW = plotW / days.length;
            const barW = Math.min(44, Math.max(10, slotW * 0.56));
            const labelStep = Math.max(1, Math.ceil(days.length / 7));
            const hoverPts = [];

            days.forEach((d, idx) => {
                const barH = Math.max(4, (d.liters / maxVal) * plotH);
                const x = pad.left + idx * slotW + (slotW - barW) / 2;
                const y = pad.top + plotH - barH;
                const grad = ctx.createLinearGradient(0, y, 0, pad.top + plotH);
                if (d.met_goal) {
                    grad.addColorStop(0, "#34d399");
                    grad.addColorStop(1, "#0f8a5f");
                } else {
                    grad.addColorStop(0, "#7dd3fc");
                    grad.addColorStop(0.55, "#38bdf8");
                    grad.addColorStop(1, "#2563eb");
                }
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.roundRect ? ctx.roundRect(x, y, barW, barH, [7, 7, 0, 0]) : ctx.rect(x, y, barW, barH);
                ctx.fill();

                if (idx % labelStep === 0 || idx === days.length - 1) {
                    ctx.fillStyle = cp.label;
                    ctx.textAlign = "center";
                    ctx.textBaseline = "top";
                    ctx.fillText(d.label, x + barW / 2, pad.top + plotH + 9);
                }

                const goalTag = d.met_goal ? " &bull; Goal hit" : "";
                hoverPts.push({
                    x: x + barW / 2,
                    y,
                    html: `<strong>${d.label}</strong><br>${d.display} (${d.ml.toLocaleString()} ml) &bull; ${d.entries} drink${d.entries !== 1 ? "s" : ""}${goalTag}`,
                });
            });

            chartHoverTargets.set(canvas, { axis: "x", points: hoverPts });
            bindCanvasTooltip(canvas, tooltip);
        };

        const openPieSliceDatesModal = (slice) => {
            const modal = document.getElementById("pie-slice-dates-modal");
            const dot = document.getElementById("pie-modal-dot");
            const title = document.getElementById("pie-modal-title");
            const pct = document.getElementById("pie-modal-pct");
            const subtitle = document.getElementById("pie-modal-subtitle");
            const listEl = document.getElementById("pie-modal-dates-list");
            const pieData = analyticsData.monthly_pie || {};
            if (!modal || !slice || !listEl) return;

            if (dot) dot.style.background = slice.color || "#2563eb";
            if (title) title.textContent = slice.label || "Activity Dates";
            if (pct) pct.textContent = `${slice.pct}%`;
            const dates = Array.isArray(slice.dates) ? slice.dates : [];
            if (subtitle) {
                subtitle.textContent = `${pieData.period_label || ""} • ${dates.length} date${dates.length !== 1 ? "s" : ""} recorded`;
            }

            if (!dates.length) {
                listEl.innerHTML = '<p class="downloads-empty-note">No dates recorded for this slice in the selected range.</p>';
            } else {
                listEl.innerHTML = dates
                    .map(
                        (d) => `
                        <a href="${escapeHtmlText(d.url || "#")}" class="pie-date-row">
                            <div class="pie-date-text">
                                <strong>${escapeHtmlText(d.label)}</strong>
                                <span>${escapeHtmlText(d.detail || "")}</span>
                            </div>
                            <span class="pie-date-link-hint">Open &rarr;</span>
                        </a>`
                    )
                    .join("");
            }
            modal.hidden = false;
            modal.classList.add("is-open");
        };

        const renderMonthlyPieChart = (hoveredIndex = -1) => {
            const canvas = document.getElementById("analytics-monthly-pie-chart");
            const tooltip = document.getElementById("tooltip-monthly-pie-chart");
            const legendEl = document.getElementById("monthly-pie-legend");
            const pieData = analyticsData.monthly_pie;
            if (!canvas || !pieData) return;

            const slices =
                pieChartMode === "variation"
                    ? pieData.variation_slices || []
                    : pieData.category_slices || [];

            if (legendEl && hoveredIndex === -1 && canvas.dataset.legendMode !== pieChartMode) {
                canvas.dataset.legendMode = pieChartMode;
                legendEl.innerHTML = slices
                    .map(
                        (sl, idx) => `
                        <button type="button" class="monthly-pie-legend-row" data-pie-legend-idx="${idx}">
                            <span class="pie-dot" style="background:${escapeHtmlText(sl.color)};"></span>
                            <div class="pie-legend-text">
                                <strong>${escapeHtmlText(sl.label)}</strong>
                                <span>${escapeHtmlText(sl.detail)}</span>
                            </div>
                            <span class="pie-pct-pill">${sl.pct}%</span>
                        </button>`
                    )
                    .join("");
            }

            if (legendEl) {
                legendEl.querySelectorAll("[data-pie-legend-idx]").forEach((row) => {
                    row.classList.toggle(
                        "is-hovered",
                        Number(row.getAttribute("data-pie-legend-idx")) === hoveredIndex
                    );
                });
            }

            if (!slices.length) return;
            const setup = prepareHiDpiCanvas(canvas, 290);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const cx = width / 2;
            const cy = height / 2;
            const radius = Math.max(66, Math.min(width, height) * 0.4);
            const innerR = radius * 0.56;
            const totalDays = slices.reduce((acc, s) => acc + Number(s.days || 0), 0) || 1;

            let startAngle = -Math.PI / 2;
            const sliceArcs = [];
            slices.forEach((sl, idx) => {
                const value = Number(sl.days || 0);
                if (value <= 0) return;
                const angle = (value / totalDays) * Math.PI * 2;
                const endAngle = startAngle + angle;
                const midAngle = (startAngle + endAngle) / 2;
                const isHover = idx === hoveredIndex;
                const popOut = isHover ? 9 : 0;
                const ox = cx + Math.cos(midAngle) * popOut;
                const oy = cy + Math.sin(midAngle) * popOut;

                ctx.save();
                if (isHover) {
                    ctx.shadowColor = "rgba(15, 23, 42, 0.24)";
                    ctx.shadowBlur = 14;
                    ctx.shadowOffsetY = 4;
                }
                ctx.beginPath();
                ctx.moveTo(ox, oy);
                ctx.arc(ox, oy, isHover ? radius + 3 : radius, startAngle, endAngle);
                ctx.closePath();
                ctx.fillStyle = sl.color;
                ctx.fill();
                ctx.restore();

                if (slices.length > 1) {
                    ctx.beginPath();
                    ctx.moveTo(ox, oy);
                    ctx.arc(ox, oy, isHover ? radius + 3 : radius, startAngle, endAngle);
                    ctx.closePath();
                    ctx.strokeStyle = cp.donutSep;
                    ctx.lineWidth = isHover ? 3 : 2;
                    ctx.stroke();
                }

                sliceArcs.push({
                    idx,
                    start: startAngle,
                    end: endAngle,
                    slice: sl,
                });
                startAngle = endAngle;
            });

            // Donut hole
            ctx.beginPath();
            ctx.arc(cx, cy, innerR, 0, Math.PI * 2);
            ctx.fillStyle = cp.donutBg;
            ctx.fill();

            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            const activeSlice =
                hoveredIndex >= 0 && slices[hoveredIndex] ? slices[hoveredIndex] : null;
            if (activeSlice) {
                ctx.fillStyle = activeSlice.color;
                ctx.font = '800 22px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(`${activeSlice.pct}%`, cx, cy - 8);
                ctx.fillStyle = cp.ink2;
                ctx.font = '700 11px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(activeSlice.label.slice(0, 18), cx, cy + 14);
            } else {
                ctx.fillStyle = cp.ink;
                ctx.font = '800 20px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(`${pieData.eval_days || 0} Days`, cx, cy - 8);
                ctx.fillStyle = cp.label;
                ctx.font = '600 12px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(pieData.month_short || "", cx, cy + 14);
            }

            if (canvas.dataset.pieBound !== "1") {
                canvas.dataset.pieBound = "1";
                const hitTestSlice = (ev) => {
                    const arcs = canvas.__pieArcs || [];
                    const meta = canvas.__pieMeta;
                    if (!meta || !arcs.length) return null;
                    const rect = canvas.getBoundingClientRect();
                    const mx = ev.clientX - rect.left;
                    const my = ev.clientY - rect.top;
                    const dx = mx - meta.cx;
                    const dy = my - meta.cy;
                    const dist = Math.hypot(dx, dy);
                    if (dist < meta.innerR || dist > meta.radius + 12) return null;
                    let theta = Math.atan2(dy, dx);
                    if (theta < -Math.PI / 2) theta += Math.PI * 2;
                    const hit = arcs.find((a) => theta >= a.start && theta <= a.end);
                    return hit ? { hit, mx, my, rect } : null;
                };

                canvas.addEventListener("mousemove", (ev) => {
                    const res = hitTestSlice(ev);
                    if (!res) {
                        canvas.style.cursor = "default";
                        if (tooltip) tooltip.hidden = true;
                        if (canvas.__hoveredIdx !== -1) {
                            canvas.__hoveredIdx = -1;
                            renderMonthlyPieChart(-1);
                        }
                        return;
                    }
                    canvas.style.cursor = "pointer";
                    const { hit, mx, my, rect } = res;
                    if (canvas.__hoveredIdx !== hit.idx) {
                        canvas.__hoveredIdx = hit.idx;
                        renderMonthlyPieChart(hit.idx);
                    }
                    if (tooltip) {
                        const s = hit.slice;
                        tooltip.innerHTML = `<strong>${escapeHtmlText(s.label)}</strong><br>${s.pct}% (${escapeHtmlText(s.detail)})<br><span style="color:#2563eb;font-weight:700;">Click to view dates</span>`;
                        tooltip.hidden = false;
                        tooltip.style.left = `${Math.min(Math.max(8, mx + 14), Math.max(8, rect.width - tooltip.offsetWidth - 8))}px`;
                        tooltip.style.top = `${Math.max(8, my - tooltip.offsetHeight - 10)}px`;
                    }
                });

                canvas.addEventListener("mouseleave", () => {
                    canvas.style.cursor = "default";
                    if (tooltip) tooltip.hidden = true;
                    if (canvas.__hoveredIdx !== -1) {
                        canvas.__hoveredIdx = -1;
                        renderMonthlyPieChart(-1);
                    }
                });

                canvas.addEventListener("click", (ev) => {
                    const res = hitTestSlice(ev);
                    if (res && res.hit && res.hit.slice) {
                        openPieSliceDatesModal(res.hit.slice);
                    }
                });
            }

            if (legendEl && legendEl.dataset.pieLegendBound !== "1") {
                legendEl.dataset.pieLegendBound = "1";
                legendEl.addEventListener("mouseover", (ev) => {
                    const row = ev.target.closest("[data-pie-legend-idx]");
                    if (!row) return;
                    const idx = Number(row.getAttribute("data-pie-legend-idx"));
                    if (canvas.__hoveredIdx !== idx) {
                        canvas.__hoveredIdx = idx;
                        renderMonthlyPieChart(idx);
                    }
                });
                legendEl.addEventListener("mouseleave", () => {
                    if (canvas.__hoveredIdx !== -1) {
                        canvas.__hoveredIdx = -1;
                        renderMonthlyPieChart(-1);
                    }
                });
                legendEl.addEventListener("click", (ev) => {
                    const row = ev.target.closest("[data-pie-legend-idx]");
                    if (!row) return;
                    const idx = Number(row.getAttribute("data-pie-legend-idx"));
                    const curSlices =
                        pieChartMode === "variation"
                            ? (analyticsData.monthly_pie || {}).variation_slices || []
                            : (analyticsData.monthly_pie || {}).category_slices || [];
                    if (curSlices[idx]) {
                        openPieSliceDatesModal(curSlices[idx]);
                    }
                });
            }

            canvas.__pieArcs = sliceArcs;
            canvas.__pieMeta = { cx, cy, radius, innerR };
            if (canvas.__hoveredIdx === undefined) canvas.__hoveredIdx = -1;
        };

        const piePeriodSelect = document.querySelector("[data-pie-period-select]");
        if (piePeriodSelect) {
            const syncPieSubinputs = () => {
                const chosen = piePeriodSelect.value;
                document.querySelectorAll("[data-pie-subinput]").forEach((el) => {
                    el.hidden = el.getAttribute("data-pie-subinput") !== chosen;
                });
            };
            piePeriodSelect.addEventListener("change", syncPieSubinputs);
            syncPieSubinputs();
        }

        const renderNutritionChart = () => {
            const canvas = document.getElementById("analytics-nutrition-chart");
            const tooltip = document.getElementById("tooltip-nutrition-chart");
            const days = analyticsData.nutrition_day_series || [];
            if (!canvas || !days.length) return;

            const isProtein = nutritionChartMode === "protein";
            const goalVal = Number(
                isProtein ? analyticsData.nutrition_prot_goal : analyticsData.nutrition_cal_goal
            ) || 0;
            const setup = prepareHiDpiCanvas(canvas, 240);
            if (!setup) return;
            const { ctx, width, height } = setup;

            const pad = { top: 20, right: 18, bottom: 32, left: 54 };
            const plotW = width - pad.left - pad.right;
            const plotH = height - pad.top - pad.bottom;
            const vals = days.map((d) => (isProtein ? d.protein : d.kcal));
            const maxVal = Math.max(goalVal || 10, ...vals) * 1.18;

            ctx.font = '600 11px "Plus Jakarta Sans", system-ui, -apple-system, sans-serif';
            for (let g = 0; g <= 4; g += 1) {
                const gy = pad.top + (g / 4) * plotH;
                const gVal = maxVal * (1 - g / 4);
                ctx.strokeStyle = cp.grid;
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = cp.label;
                ctx.textAlign = "right";
                ctx.textBaseline = "middle";
                ctx.fillText(
                    isProtein ? `${Math.round(gVal)}g` : Math.round(gVal).toLocaleString(),
                    pad.left - 8,
                    gy
                );
            }

            if (goalVal > 0) {
                const gy = pad.top + plotH - (goalVal / maxVal) * plotH;
                ctx.save();
                ctx.setLineDash([6, 5]);
                ctx.strokeStyle = isProtein ? cp.goalProt : cp.goalCal;
                ctx.lineWidth = 1.4;
                ctx.beginPath();
                ctx.moveTo(pad.left, gy);
                ctx.lineTo(pad.left + plotW, gy);
                ctx.stroke();
                ctx.fillStyle = isProtein ? cp.goalProtText : cp.goalCalText;
                ctx.textAlign = "right";
                ctx.textBaseline = "bottom";
                ctx.fillText(
                    isProtein ? `Goal: ${goalVal} g` : `Goal: ${goalVal} kcal`,
                    pad.left + plotW,
                    gy - 4
                );
                ctx.restore();
            }

            const slotW = plotW / days.length;
            const barW = Math.min(44, Math.max(10, slotW * 0.56));
            const labelStep = Math.max(1, Math.ceil(days.length / 7));
            const hoverPts = [];

            days.forEach((d, idx) => {
                const val = isProtein ? d.protein : d.kcal;
                const barH = Math.max(4, (val / maxVal) * plotH);
                const x = pad.left + idx * slotW + (slotW - barW) / 2;
                const y = pad.top + plotH - barH;
                const grad = ctx.createLinearGradient(0, y, 0, pad.top + plotH);
                if (isProtein) {
                    grad.addColorStop(0, d.met_protein ? "#34d399" : "#60a5fa");
                    grad.addColorStop(1, d.met_protein ? "#0f8a5f" : "#2563eb");
                } else {
                    grad.addColorStop(0, "#a78bfa");
                    grad.addColorStop(1, "#6d5ce7");
                }
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.roundRect ? ctx.roundRect(x, y, barW, barH, [7, 7, 0, 0]) : ctx.rect(x, y, barW, barH);
                ctx.fill();

                if (idx % labelStep === 0 || idx === days.length - 1) {
                    ctx.fillStyle = cp.label;
                    ctx.textAlign = "center";
                    ctx.textBaseline = "top";
                    ctx.fillText(d.label, x + barW / 2, pad.top + plotH + 9);
                }

                hoverPts.push({
                    x: x + barW / 2,
                    y,
                    html: `<strong>${d.label}</strong><br>${d.kcal} kcal &bull; ${d.protein} g protein &bull; ${d.items} item${d.items !== 1 ? "s" : ""}`,
                });
            });

            chartHoverTargets.set(canvas, { axis: "x", points: hoverPts });
            bindCanvasTooltip(canvas, tooltip);
        };

        let consistencyPeriod = (analyticsData.consistency && analyticsData.consistency.default_period) || "monthly";

        const drawMiniConsistencyDonut = (metricKey, metricData, hoveredIdx = -1) => {
            const canvas = document.getElementById(`consistency-${metricKey}-chart`);
            const tooltip = document.getElementById(`tooltip-consistency-${metricKey}`);
            const legendEl = document.getElementById(`legend-consistency-${metricKey}`);
            const summaryEl = document.getElementById(`consistency-${metricKey}-summary`);
            const badgeEl = document.getElementById(`consistency-${metricKey}-badge`);
            if (!canvas || !metricData) return;

            if (summaryEl) summaryEl.textContent = metricData.summary || "";
            if (badgeEl) badgeEl.textContent = `${metricData.pct}%`;

            const slices = metricData.slices || [];
            if (legendEl) {
                const legendKey = `${consistencyPeriod}:${metricKey}`;
                if (legendEl.dataset.renderedKey !== legendKey) {
                    legendEl.dataset.renderedKey = legendKey;
                    legendEl.innerHTML = slices
                        .map(
                            (sl, idx) =>
                                `<button type="button" class="consistency-legend-row" data-cons-legend-idx="${idx}">` +
                                `<span class="pie-dot" style="background:${escapeHtmlText(sl.color)}"></span>` +
                                `<span class="consistency-legend-label">${escapeHtmlText(sl.label)}</span>` +
                                `<strong class="consistency-legend-pct">${sl.pct}%</strong>` +
                                `<span class="consistency-legend-days">(${sl.days}d)</span>` +
                                `</button>`
                        )
                        .join("");
                }
                legendEl.querySelectorAll("[data-cons-legend-idx]").forEach((row) => {
                    row.classList.toggle("is-hovered", Number(row.getAttribute("data-cons-legend-idx")) === hoveredIdx);
                });
            }

            const setup = prepareHiDpiCanvas(canvas, 200);
            if (!setup) return;
            const { ctx, width, height } = setup;
            const cx = width / 2;
            const cy = height / 2;
            const radius = Math.max(54, Math.min(width, height) * 0.42);
            const innerR = radius * 0.62;
            const total = slices.reduce((acc, s) => acc + Number(s.days || 0), 0) || 1;

            let startAngle = -Math.PI / 2;
            const arcs = [];
            slices.forEach((sl, idx) => {
                const val = Number(sl.days || 0);
                if (val <= 0) return;
                const angle = (val / total) * Math.PI * 2;
                const endAngle = startAngle + angle;
                const midAngle = (startAngle + endAngle) / 2;
                const isHover = idx === hoveredIdx;
                const pop = isHover ? 6 : 0;
                const ox = cx + Math.cos(midAngle) * pop;
                const oy = cy + Math.sin(midAngle) * pop;

                ctx.beginPath();
                ctx.moveTo(ox, oy);
                ctx.arc(ox, oy, isHover ? radius + 2 : radius, startAngle, endAngle);
                ctx.closePath();
                ctx.fillStyle = sl.color;
                ctx.fill();

                if (slices.length > 1) {
                    ctx.strokeStyle = cp.donutSep;
                    ctx.lineWidth = isHover ? 2.5 : 2;
                    ctx.stroke();
                }
                arcs.push({ idx, start: startAngle, end: endAngle, slice: sl });
                startAngle = endAngle;
            });

            ctx.beginPath();
            ctx.arc(cx, cy, innerR, 0, Math.PI * 2);
            ctx.fillStyle = cp.donutBg;
            ctx.fill();

            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            const activeSlice = hoveredIdx >= 0 && slices[hoveredIdx] ? slices[hoveredIdx] : null;
            if (activeSlice) {
                ctx.fillStyle = activeSlice.color;
                ctx.font = '800 20px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(`${activeSlice.pct}%`, cx, cy - 8);
                ctx.fillStyle = cp.ink3;
                ctx.font = '700 10px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(activeSlice.label.slice(0, 16), cx, cy + 12);
            } else {
                const centerColor =
                    metricKey === "gym" ? cp.gymCenter : metricKey === "calories" ? cp.calCenter : cp.protCenter;
                ctx.fillStyle = centerColor;
                ctx.font = '800 22px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText(`${metricData.pct}%`, cx, cy - 8);
                ctx.fillStyle = cp.label;
                ctx.font = '700 10px "Plus Jakarta Sans", system-ui, sans-serif';
                ctx.fillText("CONSISTENT", cx, cy + 12);
            }

            canvas.__consArcs = arcs;
            canvas.__consMeta = { cx, cy, radius, innerR };
            canvas.__consMetric = metricData;
            if (canvas.__consHoveredIdx === undefined) canvas.__consHoveredIdx = -1;

            if (canvas.dataset.consBound !== "1") {
                canvas.dataset.consBound = "1";
                const hitTest = (ev) => {
                    const meta = canvas.__consMeta;
                    const list = canvas.__consArcs || [];
                    if (!meta || !list.length) return null;
                    const rect = canvas.getBoundingClientRect();
                    const mx = ev.clientX - rect.left;
                    const my = ev.clientY - rect.top;
                    const dx = mx - meta.cx;
                    const dy = my - meta.cy;
                    const dist = Math.hypot(dx, dy);
                    if (dist < meta.innerR || dist > meta.radius + 10) return null;
                    let theta = Math.atan2(dy, dx);
                    if (theta < -Math.PI / 2) theta += Math.PI * 2;
                    const hit = list.find((a) => theta >= a.start && theta <= a.end);
                    return hit ? { hit, mx, my, rect } : null;
                };

                canvas.addEventListener("mousemove", (ev) => {
                    const res = hitTest(ev);
                    if (!res) {
                        canvas.style.cursor = "default";
                        if (tooltip) tooltip.hidden = true;
                        if (canvas.__consHoveredIdx !== -1) {
                            canvas.__consHoveredIdx = -1;
                            drawMiniConsistencyDonut(metricKey, canvas.__consMetric, -1);
                        }
                        return;
                    }
                    canvas.style.cursor = "pointer";
                    const { hit, mx, my, rect } = res;
                    if (canvas.__consHoveredIdx !== hit.idx) {
                        canvas.__consHoveredIdx = hit.idx;
                        drawMiniConsistencyDonut(metricKey, canvas.__consMetric, hit.idx);
                    }
                    if (tooltip) {
                        const s = hit.slice;
                        tooltip.innerHTML = `<strong>${escapeHtmlText(s.label)}</strong><br>${s.pct}% (${escapeHtmlText(s.detail)})<br><span style="color:#2563eb;font-weight:700;">Click to view dates</span>`;
                        tooltip.hidden = false;
                        tooltip.style.left = `${Math.min(Math.max(8, mx + 12), Math.max(8, rect.width - tooltip.offsetWidth - 8))}px`;
                        tooltip.style.top = `${Math.max(8, my - tooltip.offsetHeight - 8)}px`;
                    }
                });

                canvas.addEventListener("mouseleave", () => {
                    canvas.style.cursor = "default";
                    if (tooltip) tooltip.hidden = true;
                    if (canvas.__consHoveredIdx !== -1) {
                        canvas.__consHoveredIdx = -1;
                        drawMiniConsistencyDonut(metricKey, canvas.__consMetric, -1);
                    }
                });

                canvas.addEventListener("click", (ev) => {
                    const res = hitTest(ev);
                    if (res && res.hit && res.hit.slice) {
                        openPieSliceDatesModal(res.hit.slice);
                    }
                });
            }

            if (legendEl && legendEl.dataset.consLegendBound !== "1") {
                legendEl.dataset.consLegendBound = "1";
                legendEl.addEventListener("mouseover", (ev) => {
                    const row = ev.target.closest("[data-cons-legend-idx]");
                    if (!row) return;
                    const idx = Number(row.getAttribute("data-cons-legend-idx"));
                    if (canvas.__consHoveredIdx !== idx) {
                        canvas.__consHoveredIdx = idx;
                        drawMiniConsistencyDonut(metricKey, canvas.__consMetric, idx);
                    }
                });
                legendEl.addEventListener("mouseleave", () => {
                    if (canvas.__consHoveredIdx !== -1) {
                        canvas.__consHoveredIdx = -1;
                        drawMiniConsistencyDonut(metricKey, canvas.__consMetric, -1);
                    }
                });
                legendEl.addEventListener("click", (ev) => {
                    const row = ev.target.closest("[data-cons-legend-idx]");
                    if (!row) return;
                    const idx = Number(row.getAttribute("data-cons-legend-idx"));
                    const curMetric = canvas.__consMetric || {};
                    const curSlices = curMetric.slices || [];
                    if (curSlices[idx]) {
                        openPieSliceDatesModal(curSlices[idx]);
                    }
                });
            }
        };

        const renderConsistencyCharts = () => {
            const root = analyticsData.consistency;
            if (!root) return;
            const periodData = root[consistencyPeriod] || root.monthly;
            if (!periodData) return;

            const sub = document.getElementById("consistency-subtitle");
            if (sub) {
                sub.innerHTML = `<strong>${escapeHtmlText(periodData.label)}</strong> &bull; ${escapeHtmlText(periodData.date_range)} (${periodData.eval_days} days) &mdash; click any slice or legend row to view exact dates.`;
            }
            const ov = document.getElementById("consistency-overall-pct");
            const gk = document.getElementById("consistency-gym-kpi");
            const ck = document.getElementById("consistency-cal-kpi");
            const pk = document.getElementById("consistency-prot-kpi");
            if (ov) ov.textContent = `${periodData.overall_pct}%`;
            if (gk) gk.textContent = `${periodData.gym.pct}%`;
            if (ck) ck.textContent = `${periodData.calories.pct}%`;
            if (pk) pk.textContent = `${periodData.protein.pct}%`;

            drawMiniConsistencyDonut("gym", periodData.gym, -1);
            drawMiniConsistencyDonut("calories", periodData.calories, -1);
            drawMiniConsistencyDonut("protein", periodData.protein, -1);
        };

        document.querySelectorAll("[data-consistency-period]").forEach((btn) => {
            btn.addEventListener("click", () => {
                consistencyPeriod = btn.getAttribute("data-consistency-period") || "monthly";
                document.querySelectorAll("[data-consistency-period]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                ["gym", "calories", "protein"].forEach((k) => {
                    const c = document.getElementById(`consistency-${k}-chart`);
                    if (c) c.__consHoveredIdx = -1;
                });
                renderConsistencyCharts();
            });
        });

        window.__renderAnalyticsCharts = () => {
            renderConsistencyCharts();
            renderMonthlyPieChart();
            renderWeightChart();
            renderMeasurementsChart();
            renderDayChart();
            renderSplitChart();
            renderVariationChart();
            renderWaterChart();
            renderNutritionChart();
        };

        document.querySelectorAll("[data-nutrition-chart-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                nutritionChartMode = btn.getAttribute("data-nutrition-chart-mode") || "kcal";
                document.querySelectorAll("[data-nutrition-chart-mode]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                renderNutritionChart();
            });
        });

        document.querySelectorAll("[data-pie-chart-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                pieChartMode = btn.getAttribute("data-pie-chart-mode") || "category";
                document.querySelectorAll("[data-pie-chart-mode]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                const pieCanvas = document.getElementById("analytics-monthly-pie-chart");
                if (pieCanvas) {
                    pieCanvas.dataset.legendMode = "";
                    pieCanvas.__hoveredIdx = -1;
                }
                renderMonthlyPieChart(-1);
            });
        });

        document.querySelectorAll("[data-weight-chart-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                weightChartMode = btn.getAttribute("data-weight-chart-mode") || "weight";
                document.querySelectorAll("[data-weight-chart-mode]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                renderWeightChart();
            });
        });

        document.querySelectorAll("[data-split-chart-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                splitChartMode = btn.getAttribute("data-split-chart-mode") || "category";
                document.querySelectorAll("[data-split-chart-mode]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                renderSplitChart();
            });
        });

        document.querySelectorAll("[data-var-chart-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                varChartMode = btn.getAttribute("data-var-chart-mode") || "max_weight";
                document.querySelectorAll("[data-var-chart-mode]").forEach((b) => {
                    b.classList.toggle("is-active", b === btn);
                });
                renderVariationChart();
            });
        });

        document.querySelectorAll("[data-meas-legend] input").forEach((cb) => {
            cb.addEventListener("change", renderMeasurementsChart);
        });

        const varSelect = document.querySelector("[data-variation-chart-select]");
        const syncSelectedVarRow = (key) => {
            document.querySelectorAll("[data-select-variation-row]").forEach((row) => {
                row.classList.toggle(
                    "is-selected",
                    row.getAttribute("data-select-variation-row") === key
                );
            });
        };

        if (varSelect) {
            varSelect.addEventListener("change", () => {
                selectedVarKey = varSelect.value;
                syncSelectedVarRow(selectedVarKey);
                renderVariationChart();
            });
        }

        document.querySelectorAll("[data-select-variation-row]").forEach((row) => {
            row.addEventListener("click", () => {
                const key = row.getAttribute("data-select-variation-row") || "";
                if (!key) return;
                selectedVarKey = key;
                if (varSelect) varSelect.value = key;
                syncSelectedVarRow(key);
                renderVariationChart();
            });
        });

        window.__renderAnalyticsCharts();
        window.addEventListener("resize", () => {
            window.__renderAnalyticsCharts();
        });
    }

    // Unified History Filter Bar: toggle Month / Year / Range / Single Date fields dynamically.
    document.querySelectorAll("[data-history-filter-form]").forEach((formEl) => {
        const periodSelect = formEl.querySelector("[data-uhf-period]");
        const groups = formEl.querySelectorAll("[data-uhf-group]");
        if (!periodSelect || !groups.length) return;

        const syncFilterGroups = () => {
            const active = periodSelect.value || "all";
            groups.forEach((group) => {
                const match = group.getAttribute("data-uhf-group") === active;
                group.hidden = !match;
                group.querySelectorAll("input, select").forEach((ctrl) => {
                    ctrl.disabled = !match;
                });
            });
        };

        periodSelect.addEventListener("change", syncFilterGroups);
        syncFilterGroups();
    });
});
