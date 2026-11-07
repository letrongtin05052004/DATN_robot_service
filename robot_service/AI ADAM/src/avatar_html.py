def get_avatar_html(port=8008, minimalist=False):
    if minimalist:
        card_bg = "background: transparent; border: none; box-shadow: none; backdrop-filter: none; -webkit-backdrop-filter: none; max-width: 100%;"
        head_style = "width: 600px; height: 380px; background: transparent; border: none; box-shadow: none; display: flex; flex-direction: column; align-items: center; justify-content: center; animation: float 4s ease-in-out infinite; position: relative;"
        eyes_container_style = "width: 420px; margin-bottom: 60px; margin-top: 20px; filter: drop-shadow(0 0 30px rgba(0, 243, 255, 0.95)) drop-shadow(0 0 10px rgba(0, 243, 255, 0.4));"
        eye_style = "width: 110px; height: 150px; background: #00f3ff; border-radius: 55px; box-shadow: none !important;"
        eye_smile_style = "height: 70px; width: 110px; background: transparent !important; border: 12px solid #00f3ff !important; border-bottom: none !important; border-left: none !important; border-right: none !important; border-radius: 50% 50% 0 0 / 100% 100% 0 0 !important; box-shadow: none !important; filter: drop-shadow(0 0 20px #00f3ff); transform: translateY(35px);"
        eye_sad_left_style = "transform: rotate(-12deg) translateY(15px) scaleY(0.85); border-radius: 55px !important;"
        eye_sad_right_style = "transform: rotate(12deg) translateY(15px) scaleY(0.85); border-radius: 55px !important;"
        
        mouth_style = "width: 180px; height: 24px; border-bottom: 10px solid #00f3ff; border-radius: 50%; background: transparent; box-shadow: none !important;"
        mouth_smile_style = "width: 210px; height: 45px; border-bottom: 12px solid #00f3ff !important; border-radius: 50% !important; background: transparent !important; transform: translateY(-8px); box-shadow: none !important; filter: drop-shadow(0 0 15px #00f3ff);"
        mouth_sad_style = "width: 140px; height: 24px; border-top: 10px solid #00f3ff !important; border-radius: 50% !important; border-bottom: none !important; background: transparent !important; transform: translateY(20px); box-shadow: none !important; filter: drop-shadow(0 0 15px #00f3ff);"
        mouth_thinking_style = "width: 80px; height: 12px; background: #00f3ff !important; border-radius: 6px !important; border-bottom: none !important; box-shadow: 0 0 25px #00f3ff !important;"
        
        speaking_anim_0 = "height: 20px; border-radius: 50%; border-bottom: 10px solid #00f3ff; transform: scaleY(1);"
        speaking_anim_100 = "height: 60px; border-radius: 50%; border-bottom: 12px solid #00f3ff; transform: scaleY(1.3);"
        status_badge_style = "display: none;"
        float_anim_translate = "-15px"
        tracking_multiplier = 15
        
        thinking_eye_anim_keyframes = """
        @keyframes thinking-eye-anim {
            0%, 100% { 
                transform: translateY(-15px) scaleY(0.65); 
                background: #00f3ff;
            }
            50% { 
                transform: translate(15px, -20px) scaleY(0.65) rotate(8deg); 
                background: #00f3ff;
            }
        }
        """
        left_eye_clip = ""
        right_eye_clip = ""
    else:
        card_bg = "background: transparent; border: none; box-shadow: none; backdrop-filter: none; -webkit-backdrop-filter: none; max-width: 100%;"
        head_style = "width: 240px; height: 160px; background: transparent; border: none; box-shadow: none; display: flex; flex-direction: column; align-items: center; justify-content: center; animation: float 4s ease-in-out infinite; position: relative;"
        eyes_container_style = "width: 160px; margin-bottom: 25px; margin-top: 5px; filter: drop-shadow(0 0 12px rgba(0, 243, 255, 0.95));"
        eye_style = "width: 44px; height: 60px; background: #00f3ff; border-radius: 22px; box-shadow: none !important;"
        eye_smile_style = "height: 28px; width: 44px; background: transparent !important; border: 5px solid #00f3ff !important; border-bottom: none !important; border-left: none !important; border-right: none !important; border-radius: 50% 50% 0 0 / 100% 100% 0 0 !important; box-shadow: none !important; filter: drop-shadow(0 0 8px #00f3ff); transform: translateY(14px);"
        eye_sad_left_style = "transform: rotate(-12deg) translateY(6px) scaleY(0.85); border-radius: 22px !important;"
        eye_sad_right_style = "transform: rotate(12deg) translateY(6px) scaleY(0.85); border-radius: 22px !important;"
        
        mouth_style = "width: 72px; height: 10px; border-bottom: 4px solid #00f3ff; border-radius: 50%; background: transparent; box-shadow: none !important;"
        mouth_smile_style = "width: 84px; height: 18px; border-bottom: 5px solid #00f3ff !important; border-radius: 50% !important; background: transparent !important; transform: translateY(-3px); box-shadow: none !important;"
        mouth_sad_style = "width: 56px; height: 10px; border-top: 4px solid #00f3ff !important; border-radius: 50% !important; border-bottom: none !important; background: transparent !important; transform: translateY(8px); box-shadow: none !important;"
        mouth_thinking_style = "width: 32px; height: 5px; background: #00f3ff !important; border-radius: 3px !important; border-bottom: none !important; box-shadow: 0 0 10px #00f3ff !important;"
        
        speaking_anim_0 = "height: 8px; border-radius: 50%; border-bottom: 4px solid #00f3ff; transform: scaleY(1);"
        speaking_anim_100 = "height: 24px; border-radius: 50%; border-bottom: 5px solid #00f3ff; transform: scaleY(1.3);"
        status_badge_style = "display: none;"
        float_anim_translate = "-8px"
        tracking_multiplier = 6
        
        thinking_eye_anim_keyframes = """
        @keyframes thinking-eye-anim {
            0%, 100% { 
                transform: translateY(-5px) scaleY(0.65); 
                background: #00f3ff;
            }
            50% { 
                transform: translate(5px, -7px) scaleY(0.65) rotate(8deg); 
                background: #00f3ff;
            }
        }
        """
        left_eye_clip = ""
        right_eye_clip = ""

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        body {{
            background: transparent;
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            overflow: hidden;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
        }}
        .avatar-container {{
            perspective: 800px;
            width: 100%;
            display: flex;
            justify-content: center;
            align-items: center;
        }}
        .avatar-card {{
            {card_bg}
            padding: 16px;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            transition: all 0.5s ease;
        }}
        
        .avatar-head {{
            {head_style}
            transition: all 0.5s cubic-bezier(0.25, 0.8, 0.25, 1);
        }}
        
        @keyframes float {{
            0% {{ transform: translateY(0px); }}
            50% {{ transform: translateY({float_anim_translate}); }}
            100% {{ transform: translateY(0px); }}
        }}
        
        .eyes-container {{
            display: flex;
            justify-content: space-between;
            {eyes_container_style}
            position: relative;
        }}
        
        .eye {{
            {eye_style}
            transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
            position: relative;
            transform-origin: center;
        }}
        
        .eye.blink-anim {{
            animation: eye-blink 5s infinite;
        }}
        
        @keyframes eye-blink {{
            0%, 95%, 100% {{ transform: scaleY(1); }}
            97% {{ transform: scaleY(0.08); }}
        }}
        
        /* Cười (Smile) */
        .eye.smiling {{
            {eye_smile_style}
        }}
        
        /* Buồn (Sad) */
        .eye.sad.left-eye {{
            {eye_sad_left_style}
        }}
        .eye.sad.right-eye {{
            {eye_sad_right_style}
        }}
        
        /* Suy nghĩ (Thinking) */
        .eye.thinking {{
            animation: thinking-eye-anim 3s ease-in-out infinite;
        }}
        
        {thinking_eye_anim_keyframes}
        
        .mouth {{
            {mouth_style}
            transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
        }}
        
        /* Cười (Smile) */
        .mouth.smiling {{
            {mouth_smile_style}
        }}
        
        /* Buồn (Sad) */
        .mouth.sad {{
            {mouth_sad_style}
        }}
        
        /* Suy nghĩ (Thinking) */
        .mouth.thinking {{
            {mouth_thinking_style}
            animation: thinking-mouth-anim 1.5s ease-in-out infinite;
        }}
        
        @keyframes thinking-mouth-anim {{
            0%, 100% {{ transform: scaleX(1); }}
            50% {{ transform: scaleX(0.7); }}
        }}
        
        /* Nói chuyện (Speaking) */
        .mouth.speaking {{
            animation: speaking-mouth-anim 0.2s ease-in-out infinite alternate;
        }}
        
        @keyframes speaking-mouth-anim {{
            0% {{
                {speaking_anim_0}
            }}
            100% {{
                {speaking_anim_100}
            }}
        }}
        
        /* State Indicators */
        .status-badge {{
            {status_badge_style}
        }}
        
        .status-idle, .status-smiling, .status-thinking, .status-speaking {{
            background: rgba(0, 243, 255, 0.1);
            color: #00f3ff;
            border: 1px solid rgba(0, 243, 255, 0.2);
        }}
        
        .status-smiling {{
            animation: pulse 1s infinite alternate;
        }}
        
        @keyframes pulse {{
            0% {{ transform: scale(1); }}
            100% {{ transform: scale(1.05); }}
        }}
        
        /* Không đổi màu sắc của đầu AI theo trạng thái, giữ nguyên cyan */
        .avatar-head.thinking-glow,
        .avatar-head.smiling-glow,
        .avatar-head.speaking-glow {{
            border-color: #00f3ff;
        }}
    </style>
</head>
<body>
    <div class="avatar-container">
        <div class="avatar-card">
            <div class="avatar-head" id="head">
                <div class="eyes-container">
                    <div class="eye blink-anim left-eye" id="eye-left"></div>
                    <div class="eye blink-anim right-eye" id="eye-right"></div>
                </div>
                <div class="mouth" id="mouth"></div>
            </div>
            <div class="status-badge status-idle" id="status-text">ALEX - ONLINE</div>
        </div>
    </div>

    <script>
        const API_URL = "http://127.0.0.1:{port}";
        const head = document.getElementById("head");
        const eyeLeft = document.getElementById("eye-left");
        const eyeRight = document.getElementById("eye-right");
        const mouth = document.getElementById("mouth");
        const statusText = document.getElementById("status-text");
        
        let audioUnlocked = true; // Cờ mở khóa âm thanh tránh autoplay block (Đã mở mặc định do phát bằng Pygame trên host)
        
        let lastAudioVersion = 0;
        let activeAudio = null;
        let isLocallySpeaking = false;
        
        let playedQueueCount = 0; // Số câu đã phát
        let loadedQueueCount = 0; // Số câu đã tải về
        let audioPlaylist = {{}};   // Map lưu trữ: idx -> blobUrl
        let isPlayingQueue = false;
        
        let lastState = {{}};
        
        let isIdleAnimating = false;
        let lookTimer = null;
        let spinTimer = null;
        let idleTimer = null;
        let idleTimeouts = [];

        function notifySpeaking(isSpeaking) {{
            fetch(`${{API_URL}}/set_speaking?val=${{isSpeaking}}`, {{ method: "GET" }})
                .catch(err => console.warn("Lỗi gửi trạng thái nói:", err));
        }}

        async function prefetchChunk(idx) {{
            const chunkUrl = `${{API_URL}}/audio_chunk?idx=${{idx}}`;
            try {{
                const res = await fetch(chunkUrl);
                if (!res.ok) throw new Error("Network response error");
                const blob = await res.blob();
                const blobUrl = URL.createObjectURL(blob);
                audioPlaylist[idx] = blobUrl;
                
                // Nếu chưa phát hàng đợi và đây là câu tiếp theo cần phát, tiến hành phát ngay
                if (!isPlayingQueue && idx === playedQueueCount) {{
                    playNextInQueue();
                }}
            }} catch (err) {{
                console.error("Lỗi tải trước audio chunk " + idx + ":", err);
            }}
        }}

        async function playNextInQueue() {{
            const nextBlobUrl = audioPlaylist[playedQueueCount];
            if (!nextBlobUrl) {{
                // Blob chưa được tải xong, tạm dừng hàng đợi để đợi tải xong
                isPlayingQueue = false;
                isLocallySpeaking = false;
                updateUIState(lastState);
                notifySpeaking(false);
                return;
            }}

            isPlayingQueue = true;
            playedQueueCount++; // Dịch chuyển con trỏ phát
            
            if (activeAudio) {{
                activeAudio.onplaying = null;
                activeAudio.onended = null;
                activeAudio.onerror = null;
                activeAudio.pause();
                activeAudio = null;
            }}

            activeAudio = new Audio(nextBlobUrl);
            activeAudio.playbackRate = 1.25; // Tăng tốc độ phát âm thanh lên 1.25 lần
            
            activeAudio.onplaying = () => {{
                isLocallySpeaking = true;
                updateUIState(lastState);
                notifySpeaking(true);
            }};

            activeAudio.onended = () => {{
                // Giải phóng Blob URL để giải phóng RAM của trình duyệt
                URL.revokeObjectURL(nextBlobUrl);
                delete audioPlaylist[playedQueueCount - 1];
                
                // Phát ngay câu tiếp theo (0ms delay vì đã nằm sẵn trong RAM!)
                playNextInQueue();
            }};

            activeAudio.onerror = () => {{
                playNextInQueue();
            }};

            activeAudio.play().catch(err => {{
                console.warn("Lỗi phát audio chunk:", err);
                playNextInQueue();
            }});
        }}

        // Động cơ hoạt ảnh dễ thương và tinh nghịch ngẫu nhiên khi rảnh (Idle loop)
        function startIdleAnimations() {{
            if (idleTimer) return;
            scheduleNextIdleAnimation();
        }}

        function clearIdleAnimations() {{
            isIdleAnimating = false;
            if (idleTimer) {{
                clearTimeout(idleTimer);
                idleTimer = null;
            }}
            if (lookTimer) {{
                clearInterval(lookTimer);
                lookTimer = null;
            }}
            if (spinTimer) {{
                clearInterval(spinTimer);
                spinTimer = null;
            }}
            idleTimeouts.forEach(t => clearTimeout(t));
            idleTimeouts = [];
            
            // Reset style transforms
            eyeLeft.style.transform = "";
            eyeRight.style.transform = "";
            head.style.transform = "";
            mouth.style.transform = "";
            
            // Reset class names
            eyeLeft.className = "eye left-eye blink-anim";
            eyeRight.className = "eye right-eye blink-anim";
            mouth.className = "mouth";
        }}

        function scheduleNextIdleAnimation() {{
            if (idleTimer) clearTimeout(idleTimer);
            
            // Chờ một khoảng thời gian ngẫu nhiên từ 2 đến 4 giây chớp mắt bình thường, sau đó đổi sang biểu cảm dễ thương khác
            const delay = 2000 + Math.random() * 2000;
            idleTimer = setTimeout(() => {{
                playRandomIdleAnimation();
            }}, delay);
        }}

        function playRandomIdleAnimation() {{
            const isCameraTracking = (lastState.face_x !== undefined && lastState.face_x !== 0) || 
                                     (lastState.face_y !== undefined && lastState.face_y !== 0);
            
            if (lastState.thinking || isLocallySpeaking || lastState.speaking || isIdleAnimating || isCameraTracking) {{
                scheduleNextIdleAnimation();
                return;
            }}
            
            const animations = [
                triggerLookAround,
                triggerCuteBlink,
                triggerHeadTilt,
                triggerCuteSquint,
                triggerMischievousWink,
                triggerGoofyEyes,
                triggerWinkingSmile,
                triggerDizzyEyes
            ];
            
            const randomAnim = animations[Math.floor(Math.random() * animations.length)];
            randomAnim();
        }}

        function triggerLookAround() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            
            const directions = [
                {{x: -25, y: 0}},
                {{x: 25, y: 0}},
                {{x: 0, y: -20}},
                {{x: 0, y: 0}}
            ];
            
            let step = 0;
            lookTimer = setInterval(() => {{
                if (step >= directions.length) {{
                    clearInterval(lookTimer);
                    lookTimer = null;
                    eyeLeft.classList.add("blink-anim");
                    eyeRight.classList.add("blink-anim");
                    isIdleAnimating = false;
                    scheduleNextIdleAnimation();
                    return;
                }}
                const dir = directions[step];
                eyeLeft.style.transform = `translate(${{dir.x}}px, ${{dir.y}}px)`;
                eyeRight.style.transform = `translate(${{dir.x}}px, ${{dir.y}}px)`;
                step++;
            }}, 600);
        }}

        function triggerCuteBlink() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            eyeLeft.style.transform = "scaleY(0.08)";
            eyeRight.style.transform = "scaleY(0.08)";
            
            let t1 = setTimeout(() => {{
                eyeLeft.style.transform = "scaleY(1)";
                eyeRight.style.transform = "scaleY(1)";
                
                let t2 = setTimeout(() => {{
                    eyeLeft.style.transform = "scaleY(0.08)";
                    eyeRight.style.transform = "scaleY(0.08)";
                    
                    let t3 = setTimeout(() => {{
                        eyeLeft.style.transform = "scaleY(1)";
                        eyeRight.style.transform = "scaleY(1)";
                        eyeLeft.classList.add("blink-anim");
                        eyeRight.classList.add("blink-anim");
                        isIdleAnimating = false;
                        scheduleNextIdleAnimation();
                    }}, 100);
                    idleTimeouts.push(t3);
                }}, 150);
                idleTimeouts.push(t2);
            }}, 100);
            idleTimeouts.push(t1);
        }}

        function triggerHeadTilt() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            const angle = Math.random() > 0.5 ? 5 : -5;
            head.style.transform = `rotate(${{angle}}deg)`;
            
            let t1 = setTimeout(() => {{
                head.style.transform = "rotate(0deg)";
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                isIdleAnimating = false;
                scheduleNextIdleAnimation();
            }}, 1500);
            idleTimeouts.push(t1);
        }}

        function triggerCuteSquint() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            eyeLeft.style.transform = "scaleY(0.4)";
            eyeRight.style.transform = "scaleY(0.4)";
            mouth.classList.add("smiling");
            
            let t1 = setTimeout(() => {{
                eyeLeft.style.transform = "scaleY(1)";
                eyeRight.style.transform = "scaleY(1)";
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                if (lastState.emotion !== "happy" && !lastState.smiling) {{
                    mouth.classList.remove("smiling");
                }}
                isIdleAnimating = false;
                scheduleNextIdleAnimation();
            }}, 1200);
            idleTimeouts.push(t1);
        }}

        function triggerMischievousWink() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            eyeLeft.style.transform = "scaleY(0.08)";
            mouth.classList.add("smiling");
            
            let t1 = setTimeout(() => {{
                eyeLeft.style.transform = "scaleY(1)";
                
                let t2 = setTimeout(() => {{
                    eyeRight.style.transform = "scaleY(0.08)";
                    
                    let t3 = setTimeout(() => {{
                        eyeRight.style.transform = "scaleY(1)";
                        eyeLeft.classList.add("blink-anim");
                        eyeRight.classList.add("blink-anim");
                        if (lastState.emotion !== "happy" && !lastState.smiling) {{
                            mouth.classList.remove("smiling");
                        }}
                        isIdleAnimating = false;
                        scheduleNextIdleAnimation();
                    }}, 300);
                    idleTimeouts.push(t3);
                }}, 300);
                idleTimeouts.push(t2);
            }}, 500);
            idleTimeouts.push(t1);
        }}

        function triggerGoofyEyes() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            eyeLeft.style.transform = "translateX(25px)";
            eyeRight.style.transform = "translateX(-25px)";
            mouth.style.transform = "skewX(15deg) scaleX(0.8)";
            
            let t1 = setTimeout(() => {{
                eyeLeft.style.transform = "translate(0, 0)";
                eyeRight.style.transform = "translate(0, 0)";
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                mouth.style.transform = "";
                isIdleAnimating = false;
                scheduleNextIdleAnimation();
            }}, 1500);
            idleTimeouts.push(t1);
        }}

        function triggerWinkingSmile() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            eyeLeft.classList.add("smiling");
            eyeRight.style.transform = "scaleY(0.08)";
            mouth.classList.add("smiling");
            
            let t1 = setTimeout(() => {{
                eyeLeft.classList.remove("smiling");
                eyeRight.style.transform = "scaleY(1)";
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                if (lastState.emotion !== "happy" && !lastState.smiling) {{
                    mouth.classList.remove("smiling");
                }}
                isIdleAnimating = false;
                scheduleNextIdleAnimation();
            }}, 1500);
            idleTimeouts.push(t1);
        }}

        function triggerDizzyEyes() {{
            isIdleAnimating = true;
            eyeLeft.classList.remove("blink-anim");
            eyeRight.classList.remove("blink-anim");
            let angle = 0;
            spinTimer = setInterval(() => {{
                if (angle >= 360) {{
                    clearInterval(spinTimer);
                    spinTimer = null;
                    eyeLeft.style.transform = "translate(0, 0)";
                    eyeRight.style.transform = "translate(0, 0)";
                    eyeLeft.classList.add("blink-anim");
                    eyeRight.classList.add("blink-anim");
                    isIdleAnimating = false;
                    scheduleNextIdleAnimation();
                    return;
                }}
                const rad = (angle * Math.PI) / 180;
                const x = Math.cos(rad) * 15;
                const y = Math.sin(rad) * 15;
                eyeLeft.style.transform = `translate(${{x}}px, ${{y}}px)`;
                eyeRight.style.transform = `translate(${{-x}}px, ${{-y}}px)`;
                angle += 30;
            }}, 80);
        }}

        // Theo dõi di chuột để mắt liếc nhìn (chỉ dùng khi không có webcam)
        document.addEventListener("mousemove", (e) => {{
            if (lastState.face_x !== undefined && lastState.face_x !== 0) {{
                return;
            }}
            
            if (isIdleAnimating || eyeLeft.classList.contains("smiling") || eyeLeft.classList.contains("sad") || eyeLeft.classList.contains("thinking")) {{
                return;
            }}
            
            const rect = head.getBoundingClientRect();
            const headX = rect.left + rect.width / 2;
            const headY = rect.top + rect.height / 2;
            
            const angle = Math.atan2(e.clientY - headY, e.clientX - headX);
            const distance = Math.min(15, Math.hypot(e.clientX - headX, e.clientY - headY) / 50);
            
            const moveX = Math.cos(angle) * distance;
            const moveY = Math.sin(angle) * distance;
            
            eyeLeft.style.transform = `translate(${{moveX * ({tracking_multiplier}/6)}}px, ${{moveY * ({tracking_multiplier}/6)}}px)`;
            eyeRight.style.transform = `translate(${{moveX * ({tracking_multiplier}/6)}}px, ${{moveY * ({tracking_multiplier}/6)}}px)`;
        }});
        
        document.addEventListener("mouseleave", () => {{
            if (lastState.face_x !== undefined && lastState.face_x !== 0) return;
            if (isIdleAnimating) return;
            if (!eyeLeft.classList.contains("smiling") && !eyeLeft.classList.contains("sad") && !eyeLeft.classList.contains("thinking")) {{
                eyeLeft.style.transform = "";
                eyeRight.style.transform = "";
            }}
        }});

        function playAudio(version) {{
            if (activeAudio) {{
                activeAudio.pause();
                activeAudio = null;
            }}
            
            isLocallySpeaking = false;
            updateUIState(lastState);
            notifySpeaking(false);
            
            activeAudio = new Audio(`${{API_URL}}/audio.mp3?v=${{version}}`);
            activeAudio.playbackRate = 1.25; // Tăng tốc độ phát âm thanh lên 1.25 lần
            
            activeAudio.onplaying = () => {{
                isLocallySpeaking = true;
                updateUIState(lastState);
                notifySpeaking(true);
            }};
            
            activeAudio.onpause = () => {{
                isLocallySpeaking = false;
                updateUIState(lastState);
                notifySpeaking(false);
            }};
            
            activeAudio.onended = () => {{
                isLocallySpeaking = false;
                activeAudio = null;
                updateUIState(lastState);
                notifySpeaking(false);
            }};
            
            activeAudio.onerror = () => {{
                isLocallySpeaking = false;
                updateUIState(lastState);
                notifySpeaking(false);
            }};
            
            activeAudio.play().catch(err => {{
                console.warn("Không thể phát âm thanh:", err);
                isLocallySpeaking = false;
                updateUIState(lastState);
                notifySpeaking(false);
            }});
        }}

        function applyEyeTracking(state) {{
            if (state.face_x !== undefined && state.face_y !== undefined && (state.face_x !== 0 || state.face_y !== 0)) {{
                // Nếu camera đang bám theo mặt, hạn chế chạy idle để tránh xung đột
                const lookX = state.face_x * {tracking_multiplier};
                const lookY = state.face_y * {tracking_multiplier};
                
                eyeLeft.style.transform = `translate(${{lookX}}px, ${{lookY}}px)`;
                eyeRight.style.transform = `translate(${{lookX}}px, ${{lookY}}px)`;
            }}
        }}

        function updateUIState(state) {{
            if (!audioUnlocked) {{
                statusText.innerText = "🔊 CLICK VÀO HÌNH ALEX ĐỂ MỞ LOA";
                statusText.className = "status-badge status-smiling";
                return;
            }}

            const isAIIdle = !(state.thinking || isLocallySpeaking || state.speaking || state.emotion === "sad" || state.smiling || state.emotion === "happy");
            
            if (!isAIIdle) {{
                if (isIdleAnimating || idleTimer) {{
                    clearIdleAnimations();
                }}
            }} else {{
                if (!isIdleAnimating && !idleTimer) {{
                    scheduleNextIdleAnimation();
                }}
            }}
            
            if (isIdleAnimating) {{
                statusText.className = "status-badge status-idle";
                if (state.error) {{
                    statusText.innerText = "Lỗi Camera ⚠️";
                    statusText.title = state.error;
                }} else {{
                    statusText.innerText = "Alex - Online";
                }}
                return;
            }}
            
            eyeLeft.style.transform = "";
            eyeRight.style.transform = "";
            head.style.transform = "";
            mouth.style.transform = "";
            
            eyeLeft.className = "eye left-eye";
            eyeRight.className = "eye right-eye";
            mouth.className = "mouth";
            statusText.className = "status-badge";
            
            if (isLocallySpeaking || state.speaking) {{
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                mouth.classList.add("speaking");
                statusText.classList.add("status-speaking");
                statusText.innerText = "Alex đang nói";
                
                applyEyeTracking(state);
            }}
            else if (state.thinking) {{
                eyeLeft.classList.add("thinking");
                eyeRight.classList.add("thinking");
                mouth.classList.add("thinking");
                statusText.classList.add("status-thinking");
                statusText.innerText = "Đang suy nghĩ...";
                
                if (activeAudio) {{
                    activeAudio.pause();
                    activeAudio = null;
                    isLocallySpeaking = false;
                }}
            }}
            else if (state.emotion === "sad") {{
                eyeLeft.classList.add("sad");
                eyeRight.classList.add("sad");
                mouth.classList.add("sad");
                statusText.classList.add("status-idle");
                statusText.innerText = "Sao bạn buồn thế? 🥺";
            }}
            else if (state.smiling || state.emotion === "happy") {{
                eyeLeft.classList.add("smiling");
                eyeRight.classList.add("smiling");
                mouth.classList.add("smiling");
                statusText.classList.add("status-smiling");
                statusText.innerText = "Bạn cười đẹp quá! 😊";
            }}
            else {{
                eyeLeft.classList.add("blink-anim");
                eyeRight.classList.add("blink-anim");
                statusText.classList.add("status-idle");
                if (state.error) {{
                    statusText.innerText = "Lỗi Camera ⚠️";
                    statusText.title = state.error;
                }} else {{
                    statusText.innerText = "Alex - Online";
                }}
                
                applyEyeTracking(state);
            }}
        }}

        async function pollStatus() {{
            try {{
                const res = await fetch(`${{API_URL}}/status`);
                const state = await res.json();
                lastState = state;
                
                // Nếu reset hàng đợi
                if (state.audio_queue_count === 0 && (playedQueueCount > 0 || loadedQueueCount > 0)) {{
                    for (let idx in audioPlaylist) {{
                        URL.revokeObjectURL(audioPlaylist[idx]);
                    }}
                    audioPlaylist = {{}};
                    playedQueueCount = 0;
                    loadedQueueCount = 0;
                    if (activeAudio) {{
                        activeAudio.pause();
                        activeAudio = null;
                    }}
                    isPlayingQueue = false;
                    isLocallySpeaking = false;
                    notifySpeaking(false);
                }}
                
                // Tải trước (prefetch) tất cả các đoạn âm thanh mới từ server
                if (state.audio_queue_count > loadedQueueCount) {{
                    for (let i = loadedQueueCount; i < state.audio_queue_count; i++) {{
                        prefetchChunk(i);
                    }}
                    loadedQueueCount = state.audio_queue_count;
                }}
                
                if (state.audio_version > lastAudioVersion) {{
                    lastAudioVersion = state.audio_version;
                    playAudio(state.audio_version);
                }}
                
                updateUIState(state);
            }} catch (err) {{
                console.error("Lỗi kết nối tới Avatar server:", err);
                statusText.innerText = "Mất kết nối 📡";
                statusText.className = "status-badge status-thinking";
            }}
        }}

        document.body.addEventListener("click", () => {{
            if (audioUnlocked) return;
            const unlockAudio = new Audio("data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAAA");
            unlockAudio.play().then(() => {{
                console.log("Audio unlocked successfully!");
                audioUnlocked = true;
                statusText.innerText = "Alex - Online";
                statusText.className = "status-badge status-idle";
                updateUIState(lastState);
            }}).catch(err => {{
                console.warn("Unlock failed:", err);
            }});
        }}, {{ once: true }});

        setInterval(pollStatus, 100);
        pollStatus();
        startIdleAnimations();
    </script>
</body>
</html>
"""
