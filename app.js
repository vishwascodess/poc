/**
 * AndroidVerify AI - Dedicated Golden Data Blueprint Recording & Inspection Studio
 * Real ADB Live Screencaps, UI Hierarchy Inspector, and Metadata Extraction
 */

document.addEventListener('DOMContentLoaded', () => {
    // --- DOM ELEMENTS ---
    const recordDeviceSelect = document.getElementById('recordDeviceSelect');
    const refreshDevicesBtn = document.getElementById('refreshDevicesBtn');
    const captureLiveScreenBtn = document.getElementById('captureLiveScreenBtn');
    const recorderScreenContent = document.getElementById('recorderScreenContent');
    const clickedResIdBadge = document.getElementById('clickedResIdBadge');
    const elementNameInput = document.getElementById('elementNameInput');
    const saveGoldenBtn = document.getElementById('saveGoldenBtn');
    const extractedStatusPill = document.getElementById('extractedStatusPill');
    const savedElementsList = document.getElementById('savedElementsList');
    const savedCountText = document.getElementById('savedCountText');
    const copyJsonBtn = document.getElementById('copyJsonBtn');

    // Extracted Fields Grid Elements
    const expResId = document.getElementById('expResId');
    const expClass = document.getElementById('expClass');
    const expParent = document.getElementById('expParent');
    const expVector = document.getElementById('expVector');
    const expDpSize = document.getElementById('expDpSize');
    const expFlowMode = document.getElementById('expFlowMode');
    const hierarchyTreeList = document.getElementById('hierarchyTreeList');

    // --- STATE ---
    let connectedAdbDevices = [];
    let currentSelectedSerial = "";
    let currentDeviceObj = null;
    let currentlySelectedElement = null;
    let savedGoldenRegistry = {};

    // --- ADB LIVE SCREEN & HIT-TEST INTEGRATION ---
    async function fetchLiveDevices() {
        try {
            const res = await fetch('/api/devices');
            if (res.ok) {
                connectedAdbDevices = await res.json();
                populateDeviceSelect();
            }
        } catch (e) {
            console.log("Using fallback mock devices:", e);
            connectedAdbDevices = [
                { serial: "192.168.1.12:43643", model: "Google Pixel 9a (Guidanz Active)", width: 1080, height: 2424, dpi: 480 },
                { serial: "192.168.1.15:41077", model: "Samsung Galaxy M56 5G", width: 1080, height: 2340, dpi: 450 },
                { serial: "192.168.1.5:39101", model: "Google Pixel 4a Baseline", width: 720, height: 1600, dpi: 420 }
            ];
            populateDeviceSelect();
        }
    }

    function populateDeviceSelect() {
        recordDeviceSelect.innerHTML = '';
        if (connectedAdbDevices.length === 0) {
            recordDeviceSelect.innerHTML = '<option value="">No ADB Devices Connected</option>';
            return;
        }

        connectedAdbDevices.forEach((dev, idx) => {
            const opt = document.createElement('option');
            opt.value = dev.serial;
            opt.textContent = `📱 ${dev.model} (${dev.serial}) - ${dev.width}×${dev.height} px (${dev.dpi} DPI)`;
            if (idx === 0) opt.selected = true;
            recordDeviceSelect.appendChild(opt);
        });

        currentSelectedSerial = connectedAdbDevices[0].serial;
        currentDeviceObj = connectedAdbDevices[0];
        loadCleanDeviceScreen(currentSelectedSerial);
    }

    function loadCleanDeviceScreen(serial) {
        if (!serial) return;
        
        extractedStatusPill.textContent = "FETCHING LIVE SCREEN...";
        extractedStatusPill.style.background = "rgba(234, 179, 8, 0.15)";
        extractedStatusPill.style.color = "var(--warn-yellow)";

        const timestamp = Date.now();
        const imgUrl = `/api/screenshot?serial=${serial}&t=${timestamp}`;

        renderCleanDeviceMirrorFrame(imgUrl, serial);
    }

    function renderCleanDeviceMirrorFrame(imgUrl, serial) {
        recorderScreenContent.innerHTML = '';

        const devW = currentDeviceObj ? currentDeviceObj.width : 720;
        const devH = currentDeviceObj ? currentDeviceObj.height : 1600;
        const aspectRatio = devW / float(devH);
        
        const frameW = 320;
        const frameH = Math.round(frameW / aspectRatio);

        const recorderMobileFrame = document.querySelector('.recorder-mobile-frame');
        if (recorderMobileFrame) {
            recorderMobileFrame.style.height = `${frameH}px`;
        }

        // 1. Clean Live Screen Screencap Image
        const mirrorImg = document.createElement('img');
        mirrorImg.src = imgUrl;
        mirrorImg.className = 'real-screen-img';
        mirrorImg.style.cursor = 'crosshair';

        // 2. Overlay Container for Reticle Ring & Bounding Boxes
        const overlayContainer = document.createElement('div');
        overlayContainer.className = 'real-overlay-container';

        recorderScreenContent.appendChild(mirrorImg);
        recorderScreenContent.appendChild(overlayContainer);

        // Click Event Handler on Screen Image -> Backend Hit Test
        mirrorImg.addEventListener('click', async (e) => {
            const rect = mirrorImg.getBoundingClientRect();
            const clickX = e.clientX - rect.left;
            const clickY = e.clientY - rect.top;
            const xPct = clickX / rect.width;
            const yPct = clickY / rect.height;

            // Draw target reticle ring at clicked coordinates
            drawTargetReticleRing(xPct * 100, yPct * 100, overlayContainer);

            extractedStatusPill.textContent = "INSPECTING CLICK IN BACKEND...";
            extractedStatusPill.style.background = "rgba(56, 189, 248, 0.15)";
            extractedStatusPill.style.color = "var(--accent-cyan)";

            try {
                const res = await fetch(`/api/inspect_click?serial=${serial}&x_pct=${xPct}&y_pct=${yPct}`);
                if (res.ok) {
                    const item = await res.json();
                    
                    currentlySelectedElement = item;
                    clickedResIdBadge.textContent = `resource_id: ${item.resource_id}`;
                    elementNameInput.value = item.name;

                    expResId.textContent = item.resource_id;
                    expClass.textContent = item.view_class;
                    expParent.textContent = item.parent_container_id;
                    expVector.textContent = `(${item.rel_x.toFixed(4)}, ${item.rel_y.toFixed(4)})`;
                    expDpSize.textContent = `${item.width_dp}dp × ${item.height_dp}dp (${item.phys_x}px, ${item.phys_y}px)`;
                    expFlowMode.textContent = `${item.container_type.toUpperCase()}_REL`;

                    // Render Full UI Hierarchy Path
                    renderHierarchyTree(item.hierarchy_chain, item.resource_id);

                    if (item.bounds_pct) {
                        drawClickedTargetBoundingBox(item.bounds_pct, overlayContainer);
                    }

                    extractedStatusPill.textContent = "LIVE SIGNATURE EXTRACTED";
                    extractedStatusPill.style.background = "rgba(34, 197, 94, 0.15)";
                    extractedStatusPill.style.color = "var(--pass-green)";
                }
            } catch (err) {
                console.log("Error inspecting click:", err);
            }
        });

        extractedStatusPill.textContent = "CLEAN ADB SCREEN MIRROR READY";
        extractedStatusPill.style.background = "rgba(56, 189, 248, 0.15)";
        extractedStatusPill.style.color = "var(--accent-cyan)";
    }

    function renderHierarchyTree(chain, selectedId) {
        if (!hierarchyTreeList) return;
        hierarchyTreeList.innerHTML = '';

        if (!chain || chain.length === 0) {
            hierarchyTreeList.innerHTML = `
                <div class="tree-node-item selected-target">
                    <span class="tree-indent">1.</span>
                    <span>🎯 Target Element [${selectedId}]</span>
                </div>
            `;
            return;
        }

        chain.forEach((node, idx) => {
            const isTarget = idx === chain.length - 1;
            const nodeDiv = document.createElement('div');
            nodeDiv.className = `tree-node-item ${isTarget ? 'selected-target' : ''}`;
            const clsShort = node.class ? node.class.split('.').pop() : 'View';
            
            const indentStr = idx > 0 ? '↳ '.repeat(idx) : '';
            nodeDiv.innerHTML = `
                <span class="tree-indent">${indentStr}${idx + 1}.</span>
                <span>${isTarget ? '🎯 ' : ''}<strong>${clsShort}</strong> [${node.resource_id}]</span>
            `;
            hierarchyTreeList.appendChild(nodeDiv);
        });
    }

    function drawTargetReticleRing(leftPct, topPct, container) {
        const prev = container.querySelector('.click-reticle-ring');
        if (prev) prev.remove();

        const ring = document.createElement('div');
        ring.className = 'click-reticle-ring';
        ring.style.cssText = `
            position: absolute;
            left: ${leftPct}%;
            top: ${topPct}%;
            width: 24px;
            height: 24px;
            transform: translate(-50%, -50%);
            border: 2px solid var(--pass-green);
            border-radius: 50%;
            box-shadow: 0 0 14px var(--pass-green), inset 0 0 8px var(--pass-green);
            pointer-events: none;
            z-index: 100;
        `;
        container.appendChild(ring);
    }

    function drawClickedTargetBoundingBox(boundsPct, container) {
        const prev = container.querySelector('.clicked-bbox-highlight');
        if (prev) prev.remove();

        const bbox = document.createElement('div');
        bbox.className = 'clicked-bbox-highlight';
        bbox.style.cssText = `
            position: absolute;
            left: ${boundsPct[0]}%;
            top: ${boundsPct[1]}%;
            width: ${boundsPct[2]}%;
            height: ${boundsPct[3]}%;
            border: 3px solid var(--pass-green);
            background: rgba(34, 197, 94, 0.25);
            box-shadow: 0 0 16px var(--pass-green);
            pointer-events: none;
            z-index: 90;
            border-radius: 4px;
        `;
        container.appendChild(bbox);
    }

    function float(val) {
        return parseFloat(val);
    }

    // --- INITIALIZATION ---
    function initStudio() {
        fetchLiveDevices();
        renderSavedRegistryList();

        if (refreshDevicesBtn) {
            refreshDevicesBtn.addEventListener('click', () => {
                fetchLiveDevices();
            });
        }

        if (captureLiveScreenBtn) {
            captureLiveScreenBtn.addEventListener('click', () => {
                if (currentSelectedSerial) {
                    loadCleanDeviceScreen(currentSelectedSerial);
                }
            });
        }

        recordDeviceSelect.addEventListener('change', (e) => {
            currentSelectedSerial = e.target.value;
            currentDeviceObj = connectedAdbDevices.find(d => d.serial === currentSelectedSerial);
            loadCleanDeviceScreen(currentSelectedSerial);
        });

        saveGoldenBtn.addEventListener('click', async () => {
            if (!currentlySelectedElement) return;

            const customName = elementNameInput.value.trim() || currentlySelectedElement.name || currentlySelectedElement.resource_id;
            const resId = currentlySelectedElement.resource_id;

            const goldenPayload = {
                name: customName,
                resource_id: resId,
                view_class: currentlySelectedElement.view_class,
                container_type: currentlySelectedElement.container_type,
                parent_container_id: currentlySelectedElement.parent_container_id,
                rel_x: currentlySelectedElement.rel_x,
                rel_y: currentlySelectedElement.rel_y,
                width_dp: currentlySelectedElement.width_dp,
                height_dp: currentlySelectedElement.height_dp,
                golden_device: {
                    name: currentDeviceObj ? currentDeviceObj.model : "Pixel 4a",
                    serial: currentSelectedSerial,
                    resolution: [currentDeviceObj ? currentDeviceObj.width : 720, currentDeviceObj ? currentDeviceObj.height : 1600],
                    dpi: currentDeviceObj ? currentDeviceObj.dpi : 420
                }
            };

            savedGoldenRegistry[resId] = goldenPayload;

            try {
                await fetch('/api/save_golden', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(goldenPayload)
                });
            } catch (e) {
                console.log("Saved locally in memory:", e);
            }

            renderSavedRegistryList();
            
            extractedStatusPill.textContent = "SAVED TO BLUEPRINT DISK";
            extractedStatusPill.style.background = "var(--pass-bg)";
            extractedStatusPill.style.color = "var(--pass-green)";

            setTimeout(() => {
                extractedStatusPill.textContent = "LIVE SIGNATURE EXTRACTED";
            }, 2000);
        });

        if (copyJsonBtn) {
            copyJsonBtn.addEventListener('click', () => {
                const jsonText = JSON.stringify(savedGoldenRegistry, null, 2);
                navigator.clipboard.writeText(jsonText).then(() => {
                    const orig = copyJsonBtn.innerHTML;
                    copyJsonBtn.innerHTML = `✓ Copied JSON Payload!`;
                    setTimeout(() => {
                        copyJsonBtn.innerHTML = orig;
                    }, 2000);
                });
            });
        }
    }

    function renderSavedRegistryList() {
        if (!savedElementsList) return;
        savedElementsList.innerHTML = '';
        const keys = Object.keys(savedGoldenRegistry);
        if (savedCountText) savedCountText.textContent = keys.length;

        keys.forEach(key => {
            const item = savedGoldenRegistry[key];
            const itemEl = document.createElement('div');
            itemEl.className = 'saved-element-item';
            itemEl.innerHTML = `
                <div class="saved-item-info">
                    <div class="saved-item-name">${item.name}</div>
                    <div class="saved-item-meta">id: ${item.resource_id} | parent: ${item.parent_container_id}</div>
                </div>
                <div class="saved-item-vector">(${item.rel_x.toFixed(4)}, ${item.rel_y.toFixed(4)})</div>
            `;
            savedElementsList.appendChild(itemEl);
        });
    }

    initStudio();
});
