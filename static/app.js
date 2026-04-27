const classInfo = {
    plastic: {
        label: "Plastic",
        description: "Plastic waste includes bottles, bags, wrappers, containers, and covers.",
        recyclable: "Yes",
        decompositionTime: "450+ years",
        color: 0x2b6cb0
    },
    paper: {
        label: "Paper",
        description: "Paper waste includes sheets, cardboard, newspapers, books, and cartons.",
        recyclable: "Yes",
        decompositionTime: "2-6 weeks",
        color: 0xb7791f
    },
    metal: {
        label: "Metal",
        description: "Metal waste includes cans, foil, tins, and other scrap metal items.",
        recyclable: "Yes",
        decompositionTime: "100+ years",
        color: 0x4a5568
    },
    glass: {
        label: "Glass",
        description: "Glass waste includes bottles, jars, and other transparent rigid containers.",
        recyclable: "Yes",
        decompositionTime: "1 million years",
        color: 0x2f855a
    },
    organic: {
        label: "Organic",
        description: "Organic waste includes food scraps, leaves, peels, and plant material.",
        recyclable: "Yes (Composting)",
        decompositionTime: "1-6 months",
        color: 0x805ad5
    }
};

const state = {
    cameraStream: null,
    sceneReady: false,
    sceneState: null
};

const elements = {
    uploadForm: document.getElementById("uploadForm"),
    fileInput: document.getElementById("fileInput"),
    fileLabel: document.querySelector(".file-label"),
    loadingSpinner: document.getElementById("loadingSpinner"),
    resultsSection: document.getElementById("resultsSection"),
    uploadedImage: document.getElementById("uploadedImage"),
    finalClass: document.getElementById("finalClass"),
    finalConfidence: document.getElementById("finalConfidence"),
    modelNameText: document.getElementById("modelNameText"),
    binNameText: document.getElementById("binNameText"),
    consensusText: document.getElementById("consensusText"),
    segregationMessage: document.getElementById("segregationMessage"),
    topPredictions: document.getElementById("topPredictions"),
    classDetails: document.getElementById("classDetails"),
    simulationStatus: document.getElementById("simulationStatus"),
    resetBtn: document.getElementById("resetBtn"),
    binGallery: document.getElementById("binGallery"),
    cameraFeed: document.getElementById("cameraFeed"),
    captureCanvas: document.getElementById("captureCanvas"),
    cameraPlaceholder: document.getElementById("cameraPlaceholder"),
    startCameraBtn: document.getElementById("startCameraBtn"),
    captureBtn: document.getElementById("captureBtn"),
    stopCameraBtn: document.getElementById("stopCameraBtn"),
    threeScene: document.getElementById("threeScene")
};

function updateFileLabel(file) {
    document.querySelector(".file-label .upload-text").textContent = `Selected: ${file.name}`;
}

function showLoading(show) {
    elements.loadingSpinner.style.display = show ? "flex" : "none";
}

async function submitFile(file, previewUrl = null) {
    const formData = new FormData();
    formData.append("file", file);
    showLoading(true);
    elements.resultsSection.style.display = "none";

    try {
        const response = await fetch("/predict", {
            method: "POST",
            body: formData
        });
        const data = await response.json();
        if (!response.ok || !data.success) {
            throw new Error(data.error || "Prediction failed");
        }
        displayResults(data, previewUrl || data.image_path);
    } catch (error) {
        alert(error.message);
    } finally {
        showLoading(false);
    }
}

function displayResults(data, previewImage) {
    const prediction = data.prediction;
    const finalClass = prediction.class_key;
    const info = classInfo[finalClass];

    elements.uploadedImage.src = previewImage;
    elements.finalClass.textContent = prediction.label;
    elements.finalConfidence.textContent = prediction.confidence;
    elements.modelNameText.textContent = `Model: ${data.model_name}`;
    elements.binNameText.textContent = `Bin: ${prediction.bin_name}`;
    elements.consensusText.innerHTML = `<strong>DETECTED</strong> - ${prediction.label} waste should go to the ${prediction.bin_name}.`;
    elements.segregationMessage.innerHTML = `Detected waste type: <strong>${prediction.label}</strong>. Move it to the <strong>${prediction.bin_name}</strong>.`;
    elements.simulationStatus.textContent = `Moving to ${prediction.bin_name}`;

    elements.topPredictions.innerHTML = data.top_predictions.map((item) => `
        <div class="top-prediction-row">
            <span>${item.label}</span>
            <strong>${item.confidence}</strong>
        </div>
    `).join("");

    elements.classDetails.innerHTML = `
        <div class="class-detail">
            <div>
                <h4>${info.label}</h4>
                <p><strong>Description:</strong> ${prediction.description}</p>
                <p><strong>Recyclable:</strong> ${prediction.recyclable}</p>
                <p><strong>Decomposition Time:</strong> ${prediction.decomposition_time}</p>
            </div>
        </div>
    `;

    animateThreeScene(finalClass);
    loadBin(finalClass);

    elements.resultsSection.style.display = "block";
    elements.resultsSection.scrollIntoView({ behavior: "smooth" });
}

function resetForm() {
    elements.uploadForm.reset();
    elements.resultsSection.style.display = "none";
    document.querySelector(".file-label .upload-text").textContent = "Click to choose an image or drag and drop it here";
    elements.simulationStatus.textContent = "Waiting for prediction";
    resetThreeWaste();
}

async function loadBin(binName) {
    elements.binGallery.innerHTML = "<p class='bin-loading-text'>Loading stored images...</p>";
    try {
        const response = await fetch(`/bin_contents?bin=${binName}`);
        const data = await response.json();
        if (!data.files || data.files.length === 0) {
            elements.binGallery.innerHTML = `<p class="bin-empty-text">No images stored in the ${binName} bin yet.</p>`;
            return;
        }
        elements.binGallery.innerHTML = data.files.map((url) => `
            <div class="bin-thumb">
                <img src="${url}" alt="Stored ${binName} waste image">
            </div>
        `).join("");
    } catch (error) {
        elements.binGallery.innerHTML = "<p class='bin-empty-text'>Unable to load bin contents.</p>";
    }
}

async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        alert("Camera access is not supported in this browser.");
        return;
    }

    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: {
                facingMode: "environment",
                width: { ideal: 1280 },
                height: { ideal: 720 }
            },
            audio: false
        });

        state.cameraStream = stream;
        elements.cameraFeed.srcObject = stream;
        elements.cameraPlaceholder.style.display = "none";
        elements.cameraFeed.style.display = "block";
    } catch (error) {
        alert(`Unable to start camera: ${error.message}`);
    }
}

function stopCamera() {
    if (state.cameraStream) {
        state.cameraStream.getTracks().forEach((track) => track.stop());
        state.cameraStream = null;
    }
    elements.cameraFeed.srcObject = null;
    elements.cameraFeed.style.display = "none";
    elements.cameraPlaceholder.style.display = "flex";
}

async function captureAndClassify() {
    if (!state.cameraStream) {
        alert("Start the camera first.");
        return;
    }

    const video = elements.cameraFeed;
    const canvas = elements.captureCanvas;
    const width = video.videoWidth || 640;
    const height = video.videoHeight || 480;
    canvas.width = width;
    canvas.height = height;

    const context = canvas.getContext("2d");
    context.drawImage(video, 0, 0, width, height);

    const previewUrl = canvas.toDataURL("image/png");
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    const file = new File([blob], "webcam_capture.png", { type: "image/png" });
    await submitFile(file, previewUrl);
}

function initThreeScene() {
    if (typeof THREE === "undefined") {
        elements.simulationStatus.textContent = "Three.js could not be loaded";
        return;
    }

    const container = elements.threeScene;
    const width = container.clientWidth || 960;
    const height = container.clientHeight || 420;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xeaf4ff);
    scene.fog = new THREE.Fog(0xeaf4ff, 12, 28);

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.set(0, 9, 16);
    camera.lookAt(0, 0, 0);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    renderer.shadowMap.enabled = true;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const ambientLight = new THREE.AmbientLight(0xffffff, 1.4);
    scene.add(ambientLight);

    const directionalLight = new THREE.DirectionalLight(0xffffff, 1.2);
    directionalLight.position.set(5, 12, 8);
    directionalLight.castShadow = true;
    scene.add(directionalLight);

    const floor = new THREE.Mesh(
        new THREE.PlaneGeometry(24, 18),
        new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.9, metalness: 0.05 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    const lane = new THREE.Mesh(
        new THREE.BoxGeometry(15, 0.25, 2.8),
        new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.85 })
    );
    lane.position.set(0, 0.12, 0);
    lane.receiveShadow = true;
    scene.add(lane);

    const waste = new THREE.Mesh(
        new THREE.BoxGeometry(1.2, 1.2, 1.2),
        new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.5, metalness: 0.1 })
    );
    waste.position.set(-6, 0.8, 0);
    waste.castShadow = true;
    scene.add(waste);

    const binTargets = {
        plastic: new THREE.Vector3(-5.8, 0.8, -4.8),
        paper: new THREE.Vector3(-2.9, 0.8, -4.8),
        metal: new THREE.Vector3(0.0, 0.8, -4.8),
        glass: new THREE.Vector3(2.9, 0.8, -4.8),
        organic: new THREE.Vector3(5.8, 0.8, -4.8)
    };

    const bins = {};
    Object.entries(classInfo).forEach(([key, info], index) => {
        const x = -5.8 + index * 2.9;
        const body = new THREE.Mesh(
            new THREE.BoxGeometry(1.8, 2.2, 1.8),
            new THREE.MeshStandardMaterial({ color: info.color, roughness: 0.6, metalness: 0.2 })
        );
        body.position.set(x, 1.1, -4.8);
        body.castShadow = true;
        body.receiveShadow = true;
        scene.add(body);

        const lid = new THREE.Mesh(
            new THREE.BoxGeometry(2.0, 0.24, 2.0),
            new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5 })
        );
        lid.position.set(x, 2.28, -4.8);
        scene.add(lid);

        bins[key] = body;
    });

    state.sceneState = {
        scene,
        camera,
        renderer,
        waste,
        bins,
        currentTarget: waste.position.clone(),
        binTargets
    };
    state.sceneReady = true;

    function animate() {
        requestAnimationFrame(animate);
        if (!state.sceneState) {
            return;
        }

        const sceneState = state.sceneState;
        sceneState.waste.position.lerp(sceneState.currentTarget, 0.04);
        sceneState.waste.rotation.x += 0.01;
        sceneState.waste.rotation.y += 0.02;

        Object.entries(sceneState.bins).forEach(([key, mesh]) => {
            const target = key === sceneState.activeBin ? 1.08 : 1;
            mesh.scale.lerp(new THREE.Vector3(target, target, target), 0.08);
        });

        renderer.render(scene, camera);
    }

    animate();

    window.addEventListener("resize", () => {
        if (!state.sceneState) {
            return;
        }
        const nextWidth = container.clientWidth || 960;
        const nextHeight = container.clientHeight || 420;
        state.sceneState.camera.aspect = nextWidth / nextHeight;
        state.sceneState.camera.updateProjectionMatrix();
        state.sceneState.renderer.setSize(nextWidth, nextHeight);
    });
}

function animateThreeScene(classKey) {
    if (!state.sceneReady || !state.sceneState) {
        return;
    }

    const sceneState = state.sceneState;
    sceneState.activeBin = classKey;
    const target = sceneState.binTargets[classKey];
    if (target) {
        sceneState.currentTarget = target.clone();
        const info = classInfo[classKey];
        sceneState.waste.material.color.setHex(info.color);
    }
}

function resetThreeWaste() {
    if (!state.sceneReady || !state.sceneState) {
        return;
    }
    state.sceneState.activeBin = null;
    state.sceneState.currentTarget = new THREE.Vector3(-6, 0.8, 0);
    state.sceneState.waste.material.color.setHex(0xf97316);
}

function bindEvents() {
    elements.fileLabel.addEventListener("dragover", (event) => {
        event.preventDefault();
        elements.fileLabel.classList.add("drag-active");
    });

    elements.fileLabel.addEventListener("dragleave", () => {
        elements.fileLabel.classList.remove("drag-active");
    });

    elements.fileLabel.addEventListener("drop", (event) => {
        event.preventDefault();
        elements.fileLabel.classList.remove("drag-active");
        const files = event.dataTransfer.files;
        elements.fileInput.files = files;
        if (files.length > 0) {
            updateFileLabel(files[0]);
        }
    });

    elements.fileInput.addEventListener("change", (event) => {
        if (event.target.files.length > 0) {
            updateFileLabel(event.target.files[0]);
        }
    });

    elements.uploadForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!elements.fileInput.files.length) {
            alert("Please select an image first.");
            return;
        }
        await submitFile(elements.fileInput.files[0]);
    });

    elements.startCameraBtn.addEventListener("click", startCamera);
    elements.stopCameraBtn.addEventListener("click", stopCamera);
    elements.captureBtn.addEventListener("click", captureAndClassify);
    elements.resetBtn.addEventListener("click", resetForm);

    document.querySelectorAll(".bin-buttons button").forEach((button) => {
        button.addEventListener("click", () => loadBin(button.dataset.bin));
    });
}

document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    initThreeScene();
});
