(function(){
      "use strict";
      var errbox = document.getElementById('errbox');
      window.onerror = function(msg, src, line){ errbox.style.display='block'; errbox.textContent = '页面错误：' + msg + '（行 ' + line + '）'; };
      window.addEventListener('unhandledrejection', function(e){ errbox.style.display='block'; errbox.textContent = '页面错误：' + (e.reason && e.reason.message || e.reason); });

      /* ================= data ================= */
      var STATUS = {
        work:  { label:'正在干',   color:0x2dd4bf, chip:'st-work'  },
        wait:  { label:'等你拍板', color:0xf5b544, chip:'st-wait'  },
        stuck: { label:'卡住',     color:0xf26d6d, chip:'st-stuck' },
        done:  { label:'已收尾',   color:0x43d68a, chip:'st-done'  }
      };
      // floor: 1|2 ; pos: [x,z] on that floor
      var LINES = [
        { id:'tech',   floor:1, name:'技术线 · 修理工', zone:'一楼 · 执行层', pos:[-12.5, 3.2], status:'work',
          task:'巡检 Agent Harbor 网关：各上游延迟正常，盯 429 与超时重试。', bubble:'网关这班我盯着，有抖动先切备用通道，不让流水线冻住。', color:0x38c6e8 },
        { id:'douyin', floor:1, name:'抖音线 · 气氛组', zone:'一楼 · 执行层', pos:[-4.2, 3.2], status:'work',
          task:'剪 v13 邀请视频：几张明亮画面切换＋热门音乐，无口播轻量版。', bubble:'画面够亮、字够少，邀请码卡片放最后三秒。', color:0xf472b6 },
        { id:'pool',   floor:1, name:'码池线 · 守门员', zone:'一楼 · 执行层', pos:[4.2, 3.2], status:'wait',
          task:'码池顶码巡检完成，两个邀请码都在榜，等你确认是否追加顶码。', bubble:'JSJEH9 与 0Q3W9S 余量都还是 30/30，顶不顶你说了算。', color:0xf5b544 },
        { id:'cs',     floor:1, name:'客服线 · 前台', zone:'一楼 · 执行层', pos:[12.5, 3.2], status:'done',
          task:'今日咨询已回复完毕，新用户注册＋兑换引导话术已归档。', bubble:'48 小时内兑换这句已经置顶在话术第一条了。', color:0x43d68a },
        { id:'writer', floor:1, name:'内容线 · 写手', zone:'一楼 · 执行层', pos:[-8.3, 7.6], status:'wait',
          task:'周一分发包三版已备好：论坛版、微信群版、X 短帖版，等你定投放顺序。', bubble:'两个码分开投，计数才分得清，稿子都按这个拆好了。', color:0xa78bfa },
        { id:'data',   floor:1, name:'数据线 · 账房', zone:'一楼 · 执行层', pos:[8.3, 7.6], status:'stuck',
          task:'汇总今日 token 消耗时口径对不上：网关遥测与控制台差 4%，正在对账。', bubble:'差的那 4% 不查清，今晚的大屏数字我不敢报。', color:0xfb923c },
        { id:'rd-tech', floor:2, name:'研发区 · 技术', zone:'二楼 · 研发区', pos:[15.05, -8.4], rot:-Math.PI/2, label:[1.0, 3.0, -0.8], status:'work',
          task:'给网关加端到端尝试预算：非流式路径补齐硬截止时间。', bubble:'预算先行，超时让网关先报错，Orca 再决定重试还是降级。', color:0x38c6e8 },
        { id:'rd-qa',   floor:2, name:'研发区 · 质检', zone:'二楼 · 研发区', pos:[15.05, -5.9], rot:-Math.PI/2, label:[1.0, 3.0, -0.8], status:'stuck',
          task:'冻结故障注入跑到第 4 项（并发压测）时复现卡死，正在抓现场日志。', bubble:'复现了！先别重启，现场证据比结论值钱。', color:0xf26d6d },
        { id:'rd-bazi', floor:2, name:'研发区 · Bazi', zone:'二楼 · 研发区', pos:[15.05, -2.6], rot:-Math.PI/2, label:[1.0, 3.0, -0.8], status:'wait',
          task:'Bazi 排盘接口联调完成，等你确认上线窗口。', bubble:'接口都通了，就差你点头排个发布时间。', color:0x2dd4bf }
      ];
      var APPROVALS = [
        { lineId:'pool',   title:'码池线 · 守门员', desc:'两个邀请码是否立即各顶一次？（顶码每 6 小时可重复）' },
        { lineId:'writer', title:'内容线 · 写手', desc:'周一分发包先投论坛版还是微信群版？' },
        { lineId:'rd-bazi',title:'研发区 · Bazi',  desc:'Bazi 排盘接口今晚 23:00 上线，可以吗？' }
      ];

      /* ================= three setup ================= */
      var stage = document.getElementById('stage');
      var renderer = new THREE.WebGLRenderer({ antialias:true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio||1, 1.5));
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFShadowMap;
      stage.appendChild(renderer.domElement);

      var scene = new THREE.Scene();
      scene.background = new THREE.Color(0x0d1520);
      if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) scene.background = new THREE.Color(0xdfe9f2);
      scene.fog = new THREE.Fog(scene.background.getHex(), 120, 220);

      var camera = new THREE.PerspectiveCamera(46, 1, 0.1, 400);
      var CAM_HOME = new THREE.Vector3(29, 21, 39), TGT_HOME = new THREE.Vector3(0, 8.5, -1);
      camera.position.copy(CAM_HOME);

      scene.add(new THREE.HemisphereLight(0xcfe8ff, 0x243447, 1.15));
      var controls = new THREE.OrbitControls(camera, renderer.domElement);
      controls.target.copy(TGT_HOME);
      controls.enableDamping = true; controls.dampingFactor = 0.06;
      controls.maxPolarAngle = Math.PI * 0.52; controls.minDistance = 8; controls.maxDistance = 110;
      var key = new THREE.DirectionalLight(0xffffff, 1.6);
      key.position.set(28, 44, 22); key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      key.shadow.camera.left=-34; key.shadow.camera.right=34; key.shadow.camera.top=34; key.shadow.camera.bottom=-20;
      scene.add(key);
      var fill = new THREE.DirectionalLight(0x9fd4ff, 0.45); fill.position.set(-26, 18, -14); scene.add(fill);
      var rim = new THREE.DirectionalLight(0x38c6e8, 0.35); rim.position.set(0, 10, -34); scene.add(rim);

      /* ================= materials ================= */
      var M = {
        slab:  new THREE.MeshPhysicalMaterial({ color:0xbfd9ea, roughness:0.35, metalness:0.05, transparent:true, opacity:0.55 }),
        slabEdge: new THREE.MeshStandardMaterial({ color:0x38c6e8, roughness:0.3, metalness:0.4, emissive:0x0a3d52 }),
        glass: new THREE.MeshPhysicalMaterial({ color:0xa8d4ea, roughness:0.06, metalness:0, transparent:true, opacity:0.13, side:THREE.DoubleSide, depthWrite:false }),
        glassRail: new THREE.MeshPhysicalMaterial({ color:0xc4e6f5, roughness:0.05, metalness:0, transparent:true, opacity:0.35, side:THREE.DoubleSide, depthWrite:false }),
        wall:  new THREE.MeshStandardMaterial({ color:0x2a3f57, roughness:0.85 }),
        floorWood: new THREE.MeshStandardMaterial({ color:0x51677e, roughness:0.8 }),
        desk:  new THREE.MeshStandardMaterial({ color:0xe8eef4, roughness:0.45 }),
        deskLeg: new THREE.MeshStandardMaterial({ color:0x8fa5ba, roughness:0.4, metalness:0.6 }),
        dark:  new THREE.MeshStandardMaterial({ color:0x182635, roughness:0.5 }),
        sofa:  new THREE.MeshStandardMaterial({ color:0x2f6f6a, roughness:0.9 }),
        sofa2: new THREE.MeshStandardMaterial({ color:0x74553a, roughness:0.9 }),
        plant: new THREE.MeshStandardMaterial({ color:0x3f9e5f, roughness:0.9 }),
        trunk: new THREE.MeshStandardMaterial({ color:0x6b4a2f, roughness:0.95 }),
        book:  new THREE.MeshStandardMaterial({ color:0x7a5ba6, roughness:0.8 }),
        gold:  new THREE.MeshStandardMaterial({ color:0xd9a441, roughness:0.35, metalness:0.7 }),
        white: new THREE.MeshStandardMaterial({ color:0xf4f8fb, roughness:0.5 })
      };
      function box(w,h,d,mat,x,y,z,parent,shadow){
        var m = new THREE.Mesh(new THREE.BoxGeometry(w,h,d), mat);
        m.position.set(x,y,z); if(shadow!==false){ m.castShadow=true; m.receiveShadow=true; }
        (parent||scene).add(m); return m;
      }
      function cyl(rt,rb,h,mat,x,y,z,parent,seg){
        var m = new THREE.Mesh(new THREE.CylinderGeometry(rt,rb,h,seg||20), mat);
        m.position.set(x,y,z); m.castShadow=true; m.receiveShadow=true; (parent||scene).add(m); return m;
      }
      function textSprite(text, opts){
        opts = opts||{}; var fs = opts.fs||44, pad=18;
        var c = document.createElement('canvas'); var g = c.getContext('2d');
        g.font = '700 '+fs+'px "PingFang SC","Microsoft YaHei",sans-serif';
        var w = Math.ceil(g.measureText(text).width)+pad*2; c.width=w; c.height=fs+pad*2;
        g = c.getContext('2d');
        g.fillStyle = opts.bg||'rgba(10,24,40,0.78)';
        g.beginPath(); g.roundRect(0,0,c.width,c.height,14); g.fill();
        g.font = '700 '+fs+'px "PingFang SC","Microsoft YaHei",sans-serif';
        g.fillStyle = opts.fg||'#eaf4fd'; g.textAlign='center'; g.textBaseline='middle';
        g.fillText(text, c.width/2, c.height/2+2);
        var tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
        var sp = new THREE.Sprite(new THREE.SpriteMaterial({ map:tex, transparent:true, depthWrite:false }));
        var s = opts.scale||0.011; sp.scale.set(c.width*s, c.height*s, 1); return sp;
      }

      /* ================= building ================= */
      var W=36, D=20, FH=8; // width, depth, floor height
      var floorY = [0, FH, FH*2];
      // ground
      var ground = new THREE.Mesh(new THREE.CircleGeometry(70, 48), new THREE.MeshStandardMaterial({ color:0x16222f, roughness:1 }));
      ground.rotation.x = -Math.PI/2; ground.position.y = -0.45; ground.receiveShadow = true; scene.add(ground);
      if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) ground.material.color.set(0xc3d3e0);

      for (var f=0; f<3; f++){
        var y = floorY[f];
        var tint = [0x2c4258, 0x33465a, 0x3d4c5e][f];
        function inlayPiece(w, d, cx, cz){
          var p = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ color:tint, roughness:0.9, transparent:true, opacity:0.55 }));
          p.rotation.x = -Math.PI/2; p.position.set(cx, y+0.005, cz); p.receiveShadow = true; scene.add(p);
        }
        if (f === 1){
          // 2F slab pulled back in front of the big screen: double-height atrium over the lobby.
          // Remaining slab: front strip (z>=1), back-left bay under the GM office, back-right block.
          box(W, 0.35, 9, M.slab, 0, y-0.18, 5.5);
          box(10, 0.35, 11, M.slab, -13, y-0.18, -4.5);
          box(4.5, 0.35, 11, M.slab, 15.75, y-0.18, -4.5);
          box(21.5, 0.36, 0.35, M.slabEdge, 2.75, y-0.18, 1.0);   // glowing atrium cut edge
          box(0.35, 0.36, 11, M.slabEdge, -8, y-0.18, -4.5);
          box(0.35, 0.36, 11, M.slabEdge, 13.5, y-0.18, -4.5);
          inlayPiece(W-1, 8.6, 0, 5.5); inlayPiece(9.6, 10.6, -13, -4.5); inlayPiece(4.1, 10.6, 15.75, -4.5);
          // glass balustrade along the atrium edge, overlooking the lobby and the screen
          var railA = box(21.5, 0.8, 0.06, M.glassRail, 2.75, y+0.4, 1.0, scene, false);
          box(21.5, 0.07, 0.1, M.deskLeg, 2.75, y+0.83, 1.0);
          var railB = box(0.06, 0.8, 11, M.glassRail, 13.5, y+0.4, -4.5, scene, false);
          box(0.1, 0.07, 11, M.deskLeg, 13.5, y+0.83, -4.5);
        } else {
          var slab = box(W, 0.35, D, M.slab, 0, y-0.18, 0); slab.material = M.slab;
          inlayPiece(W-1, D-1, 0, 0);
        }
        box(W+0.3, 0.36, 0.35, M.slabEdge, 0, y-0.18, D/2);           // glowing front edge
        box(0.35, 0.36, D+0.3, M.slabEdge, -W/2, y-0.18, 0);
        box(0.35, 0.36, D+0.3, M.slabEdge,  W/2, y-0.18, 0);
        // glass curtain: front + sides (back is solid wall with screen on 1F)
        var gh = FH-0.4;
        var front = box(W, gh, 0.08, M.glass, 0, y+gh/2, D/2); front.castShadow=false;
        var left  = box(0.08, gh, D, M.glass, -W/2, y+gh/2, 0); left.castShadow=false;
        var right = box(0.08, gh, D, M.glass,  W/2, y+gh/2, 0); right.castShadow=false;
        var back  = box(W, gh, 0.25, M.wall, 0, y+gh/2, -D/2); back.castShadow=false;
        // mullions
        for (var mx=-W/2; mx<=W/2; mx+=6){ box(0.12, gh, 0.12, M.deskLeg, mx, y+gh/2, D/2); }
        var fl = textSprite(['1F · 大堂＋执行层','2F · 运营层','3F · 董事长专属层'][f], { fs:40, scale:0.013 });
        fl.position.set(-W/2-3.4, y+2.2, D/2-1); scene.add(fl);
      }
      // roof slab over 3F office half only (terrace stays open)
      box(W*0.52, 0.3, D, M.slab, -W*0.24, floorY[2]+FH-0.2, 0);

      function glassRoom(cx, cz, w, d, y, h){
        var g = new THREE.Group(); scene.add(g);
        var hh = h||3.4;
        var a = box(w, hh, 0.07, M.glass, cx, y+hh/2, cz-d/2, g, false);
        var b = box(w, hh, 0.07, M.glass, cx, y+hh/2, cz+d/2, g, false);
        var c1 = box(0.07, hh, d, M.glass, cx-w/2, y+hh/2, cz, g, false);
        var c2 = box(0.07, hh, d, M.glass, cx+w/2, y+hh/2, cz, g, false);
        box(w, 0.12, d, M.slabEdge, cx, y+hh, cz, g, false);
        return g;
      }
      function plant(x,y,z,s){
        var g = new THREE.Group(); g.position.set(x,y,z); scene.add(g);
        cyl(0.28*s,0.34*s,0.5*s, M.sofa2, 0,0.25*s,0, g);
        cyl(0.05*s,0.07*s,0.7*s, M.trunk, 0,0.8*s,0, g);
        var leaf = new THREE.Mesh(new THREE.SphereGeometry(0.55*s, 10, 8), M.plant);
        leaf.position.y = 1.5*s; leaf.castShadow = true; g.add(leaf);
        var leaf2 = new THREE.Mesh(new THREE.SphereGeometry(0.4*s, 10, 8), M.plant);
        leaf2.position.set(0.35*s, 1.25*s, 0.15*s); g.add(leaf2);
        return g;
      }
      function sofaSet(cx, cz, y, mat, rotY){
        var g = new THREE.Group(); g.position.set(cx,y,cz); g.rotation.y = rotY||0; scene.add(g);
        box(2.6,0.5,1, mat, 0,0.45,0, g); box(2.6,0.9,0.25, mat, 0,0.8,-0.42, g);
        box(0.25,0.7,1, mat, -1.2,0.6,0, g); box(0.25,0.7,1, mat, 1.2,0.6,0, g);
        box(1.4,0.08,0.7, M.desk, 0,0.28,1.3, g);
        return g;
      }
      function bookshelf(cx, cz, y, w){
        var g = new THREE.Group(); g.position.set(cx,y,cz); scene.add(g);
        box(w, 3, 0.4, M.sofa2, 0, 1.5, 0, g);
        var cols=[0x7a5ba6,0x38618c,0x9e4f3f,0x3f7d5a,0xb98a2f,0x51677e];
        for (var r=0;r<3;r++) for (var i=0;i<Math.floor(w/0.42);i++){
          var bm = new THREE.MeshStandardMaterial({ color: cols[(r*3+i)%cols.length], roughness:0.85 });
          box(0.3, 0.72, 0.26, bm, -w/2+0.35+i*0.42, 0.55+r*0.95, 0.08, g);
        }
        return g;
      }

      /* ---- stairs: two glass-railed staircases (left & right), sloped steps ---- */
      function staircase(xSide){
        var g = new THREE.Group(); scene.add(g);
        for (var f=0; f<2; f++){
          var y0 = floorY[f];
          for (var s=0; s<10; s++){
            var t = s/10;
            var step = box(2.2, 0.14, 0.95, M.slab, xSide, y0 + t*FH + 0.35, -6.5 + t*11, g);
            step.material = M.glassRail;
          }
          // sloped glass railing
          var len = Math.sqrt(11*11 + FH*FH);
          var rail = box(0.06, 1, len, M.glassRail, xSide + (xSide<0? -1.15: 1.15), y0 + FH/2 + 1.1, -1, g, false);
          rail.rotation.x = Math.atan2(FH, 11) * (1); rail.rotation.x = -Math.atan2(FH,11);
          rail.position.z = -6.5 + 5.5;
        }
        var lb = textSprite('玻璃楼梯', { fs:34, scale:0.009 });
        lb.position.set(xSide, floorY[1]+3.4, -1); scene.add(lb);
      }
      staircase(-W/2+1.6); staircase(W/2-1.6);

      /* ---- big screen on the lobby's double-height back wall (16.9 x 7.1, spans 1F+2F) ---- */
      var screenCanvas = document.createElement('canvas'); screenCanvas.width = 2048; screenCanvas.height = 860;
      var sg = screenCanvas.getContext('2d');
      var screenData = { req: 12847, tokens: 3.26, ok: 99.2, lines: 9 };
      function drawScreen(){
        sg.fillStyle = '#06121f'; sg.fillRect(0,0,2048,860);
        sg.strokeStyle = '#2a7db5'; sg.lineWidth = 6; sg.strokeRect(12,12,2024,836);
        sg.fillStyle = '#7fd8f7'; sg.font = '700 72px "PingFang SC","Microsoft YaHei",sans-serif'; sg.textAlign='left';
        sg.fillText('MUSE 总部 · 今日数据', 72, 96);
        sg.fillStyle = '#f2faff'; sg.font = '700 44px "PingFang SC","Microsoft YaHei","Arial",sans-serif'; sg.textAlign='left';
        sg.fillText(screenClockText, 72, 156);
        sg.fillStyle = '#476b84'; sg.font = '44px sans-serif'; sg.textAlign='right';
        sg.fillText('2048 × 860 · 每日自动更新', 1976, 116);
        var cells = [
          { v: screenData.req.toLocaleString('en-US'), l:'今日请求' },
          { v: screenData.tokens.toFixed(2)+' 亿', l:'Token 消耗' },
          { v: String(screenData.lines), l:'条线在岗' },
          { v: screenData.ok.toFixed(1)+'%', l:'网关成功率' }
        ];
        cells.forEach(function(cel, i){
          var x = 72 + i*484;
          sg.fillStyle = '#0e2f4d'; sg.fillRect(x, 184, 448, 420);
          sg.strokeStyle = '#35a0dd'; sg.lineWidth = 5; sg.strokeRect(x, 184, 448, 420);
          sg.fillStyle = '#ffffff'; sg.font = '800 118px Arial,"Helvetica Neue",sans-serif'; sg.textAlign='center';
          sg.fillText(cel.v, x+224, 415);
          sg.fillStyle = '#b5e9ff'; sg.font = '700 62px "PingFang SC","Microsoft YaHei",sans-serif';
          sg.fillText(cel.l, x+224, 524);
        });
        sg.fillStyle = '#43d68a'; sg.font = '700 52px "PingFang SC","Microsoft YaHei",sans-serif'; sg.textAlign='left';
        sg.fillText('● Agent Harbor 网关运行中 · Orca 流水线待接真实状态', 72, 712);
        sg.fillStyle = '#5b7d94'; sg.font = '44px sans-serif';
        sg.fillText('模拟演示数据 · 10 秒刷新', 72, 792);
        screenTex.needsUpdate = true;
      }
      var screenTex = new THREE.CanvasTexture(screenCanvas); screenTex.colorSpace = THREE.SRGBColorSpace;
      drawScreen();
      var screenMesh = new THREE.Mesh(new THREE.PlaneGeometry(16.9, 7.1),
        new THREE.MeshBasicMaterial({ map: screenTex, toneMapped: false }));
      screenMesh.position.set(0, 8, -D/2 + 0.45); scene.add(screenMesh);
      box(17.3, 7.5, 0.18, M.dark, 0, 8, -D/2 + 0.3);
      var scrLabel = textSprite('通高大屏 · 屏前挑空', { fs:34, scale:0.009 });
      scrLabel.position.set(0, 12.4, -D/2 + 1.2); scene.add(scrLabel);

      /* ---- 1F furnishing: reception, sofa, tea counter, TikTok corner ---- */
      var y1 = floorY[0];
      box(3.4, 1.05, 0.9, M.desk, -14.5, y1+0.55, 8.6); // reception
      var recL = textSprite('前台', { fs:34, scale:0.009 }); recL.position.set(-14.5, y1+2, 8.6); scene.add(recL);
      sofaSet(-9.5, 8.6, y1, M.sofa, Math.PI);
      var teaL = textSprite('茶水台', { fs:34, scale:0.009 }); teaL.position.set(14.8, y1+2.2, 8.8); scene.add(teaL);
      box(3, 0.95, 0.8, M.sofa2, 14.8, y1+0.48, 8.8);
      cyl(0.16,0.16,0.5, M.white, 14.2, y1+1.2, 8.8); cyl(0.16,0.16,0.5, M.gold, 15.3, y1+1.2, 8.8);
      // TikTok corner (left back corner): backdrop + ring light
      box(3.2, 3.4, 0.15, new THREE.MeshStandardMaterial({ color:0x274b63, roughness:0.7 }), -15.6, y1+1.7, -8.2);
      var ring = new THREE.Mesh(new THREE.TorusGeometry(0.55, 0.07, 10, 28),
        new THREE.MeshStandardMaterial({ color:0xffffff, emissive:0xfff2cc, emissiveIntensity:1.4 }));
      ring.position.set(-15.6, y1+1.9, -7.4); scene.add(ring);
      cyl(0.04,0.04,1.4, M.dark, -15.6, y1+0.7, -7.4);
      var ttL = textSprite('TikTok 角落', { fs:34, scale:0.009 }); ttL.position.set(-15.6, y1+3.9, -7.8); scene.add(ttL);
      plant(-17, y1, 6, 1); plant(17, y1, -6, 1);

      /* ---- 2F furnishing ---- */
      var y2 = floorY[1];
      glassRoom(-12.5, -5.5, 9, 7, y2); // GM office
      box(3, 0.12, 1.3, M.desk, -12.5, y2+0.78, -5.8); box(0.14,0.78,1.1, M.deskLeg, -13.9, y2+0.39, -5.8); box(0.14,0.78,1.1, M.deskLeg, -11.1, y2+0.39, -5.8);
      bookshelf(-12.5, -8.9, y2, 5);
      var gmL = textSprite('总经理办公室', { fs:36, scale:0.01 }); gmL.position.set(-12.5, y2+4.1, -5.5); scene.add(gmL);
      // meeting room (front-left of 2F, clear of the atrium void in front of the screen)
      glassRoom(-11.8, 4.75, 8, 7, y2);
      box(4.6, 0.12, 1.8, M.desk, -11.8, y2+0.78, 4.75);
      for (var mi=0; mi<4; mi++){ box(0.55,0.75,0.55, M.dark, -13.7+mi*1.25, y2+0.38, 6.35); box(0.55,0.75,0.55, M.dark, -13.7+mi*1.25, y2+0.38, 3.15); }
      var mtL = textSprite('会议室', { fs:36, scale:0.01 }); mtL.position.set(-11.8, y2+4.1, 4.75); scene.add(mtL);
      // bar (along the left wall of 2F, counter runs front-to-back)
      box(0.9, 1.05, 4.6, M.sofa2, -17.2, y2+0.55, 4.75);
      for (var bi=0; bi<3; bi++){ cyl(0.3,0.3,0.12, M.gold, -16.3, y2+0.75, 3.25+bi*1.5); cyl(0.07,0.07,0.7, M.deskLeg, -16.3, y2+0.35, 3.25+bi*1.5); }
      var barL = textSprite('吧台 · 茶歇区', { fs:36, scale:0.01 }); barL.position.set(-16.9, y2+2.3, 4.75); scene.add(barL);
      // live room (front middle glass box)
      glassRoom(-3.5, 6.2, 6.4, 5.4, y2, 3.1);
      box(2.4, 0.1, 1, M.desk, -3.5, y2+0.75, 5.6);
      var ring2 = ring.clone(); ring2.position.set(-3.5, y2+1.9, 4.9); scene.add(ring2);
      var lvL = textSprite('直播间', { fs:36, scale:0.01 }); lvL.position.set(-3.5, y2+3.8, 6.2); scene.add(lvL);
      var rdL = textSprite('研发区', { fs:36, scale:0.01 }); rdL.position.set(15.2, y2+4.0, -5.4); scene.add(rdL);
      sofaSet(13.5, 7.8, y2, M.sofa, Math.PI);
      plant(-17, y2, -8, 0.9); plant(17.3, y2, 0.5, 0.9);

      /* ---- 3F: chairman office + terrace, NO workstations ---- */
      var y3 = floorY[2];
      glassRoom(-6.5, -3.5, 19, 11, y3, 4.2);
      // big desk
      box(4.6, 0.16, 1.8, M.sofa2, -9, y3+0.85, -4.5);
      box(0.18,0.85,1.5, M.dark, -11.1, y3+0.43, -4.5); box(0.18,0.85,1.5, M.dark, -6.9, y3+0.43, -4.5);
      box(0.7,0.5,0.06, M.dark, -9.6, y3+1.25, -4.9); // monitor
      bookshelf(-9, -8.9, y3, 9);
      var shelf2 = bookshelf(-15.8, -5, y3, 5); shelf2.rotation.y = Math.PI/2; shelf2.position.set(-16.4, y3, -3.5);
      sofaSet(-3.5, -2.5, y3, M.sofa2, -Math.PI/2);
      // tea corner
      box(1.6, 0.08, 1, M.sofa2, -1.2, y3+0.5, -7.8);
      cyl(0.14,0.14,0.3, M.gold, -1.2, y3+0.7, -7.8);
      var chL = textSprite('董事长办公室', { fs:40, scale:0.012 }); chL.position.set(-6.5, y3+5, -3.5); scene.add(chL);
      var tea3L = textSprite('茶室角', { fs:32, scale:0.008 }); tea3L.position.set(-1.2, y3+1.8, -7.8); scene.add(tea3L);
      // terrace (right half, open): railing + outdoor set + plants
      var railT = box(15, 1, 0.07, M.glassRail, 10.2, y3+0.5, D/2-0.1, scene, false);
      box(15, 0.08, 0.12, M.deskLeg, 10.2, y3+1.02, D/2-0.1);
      cyl(0.9,0.9,0.08, M.desk, 10, y3+0.75, 5); cyl(0.08,0.08,0.75, M.deskLeg, 10, y3+0.37, 5);
      var umb = cyl(0.05,0.05,2.4, M.deskLeg, 10, y3+1.2, 5); 
      var canopy = new THREE.Mesh(new THREE.ConeGeometry(1.7, 0.6, 8), new THREE.MeshStandardMaterial({ color:0xb9552f, roughness:0.85 }));
      canopy.position.set(10, y3+2.5, 5); canopy.castShadow = true; scene.add(canopy);
      plant(4.5, y3, 8.8, 1.1); plant(15.5, y3, 8.8, 1.1); plant(15.5, y3, -7, 1);
      var terL = textSprite('开敞露台', { fs:40, scale:0.012 }); terL.position.set(10.2, y3+3.4, 5); scene.add(terL);

      /* ================= robots & workstations ================= */
      function makeRobot(color){
        var g = new THREE.Group();
        var bodyMat = new THREE.MeshStandardMaterial({ color:0xe9eff5, roughness:0.35, metalness:0.25 });
        var accMat = new THREE.MeshStandardMaterial({ color:color, roughness:0.4, metalness:0.3 });
        var body = cyl(0.30, 0.36, 0.72, bodyMat, 0, 0.95, 0, g); body.scale.z = 0.8;
        var head = new THREE.Mesh(new THREE.SphereGeometry(0.30, 20, 14), bodyMat);
        head.position.y = 1.62; head.castShadow = true; g.add(head);
        var visor = box(0.42, 0.16, 0.1, new THREE.MeshStandardMaterial({ color:0x0a1622, emissive:color, emissiveIntensity:0.9, roughness:0.2 }), 0, 1.64, 0.24, g);
        cyl(0.03,0.03,0.3, accMat, 0, 1.95, 0, g);
        var tip = new THREE.Mesh(new THREE.SphereGeometry(0.06, 10, 8), new THREE.MeshStandardMaterial({ color:color, emissive:color, emissiveIntensity:1.2 }));
        tip.position.y = 2.12; g.add(tip);
        box(0.5, 0.34, 0.06, accMat, 0, 1.02, 0.27, g); // chest panel
        var armL = box(0.13, 0.55, 0.13, bodyMat, -0.48, 1.05, 0.12, g); armL.rotation.x = -0.7;
        var armR = box(0.13, 0.55, 0.13, bodyMat,  0.48, 1.05, 0.12, g); armR.rotation.x = -0.7;
        box(0.16, 0.4, 0.16, bodyMat, -0.16, 0.28, 0, g); box(0.16, 0.4, 0.16, bodyMat, 0.16, 0.28, 0, g);
        return g;
      }
      function makeChairman(){
        var g = new THREE.Group();
        var suit = new THREE.MeshStandardMaterial({ color:0x1d2c3f, roughness:0.6 });
        var skin = new THREE.MeshStandardMaterial({ color:0xe8b98d, roughness:0.65 });
        cyl(0.26, 0.32, 0.85, suit, 0, 1.05, 0, g);
        var head = new THREE.Mesh(new THREE.SphereGeometry(0.27, 18, 12), skin);
        head.position.y = 1.82; head.castShadow = true; g.add(head);
        box(0.3, 0.1, 0.3, M.dark, 0, 2.02, 0, g); // hair cap
        box(0.1, 0.3, 0.03, new THREE.MeshStandardMaterial({ color:0xd9a441, roughness:0.4 }), 0, 1.15, 0.3, g); // tie
        var aL = box(0.12, 0.6, 0.12, suit, -0.42, 1.1, 0, g); var aR = box(0.12, 0.6, 0.12, suit, 0.42, 1.1, 0, g);
        g.userData.armL = aL; g.userData.armR = aR;
        var lL = box(0.14, 0.62, 0.14, suit, -0.15, 0.31, 0, g); var lR = box(0.14, 0.62, 0.14, suit, 0.15, 0.31, 0, g);
        g.userData.legL = lL; g.userData.legR = lR;
        var tag = textSprite('董事长 HW', { fs:36, scale:0.009, bg:'rgba(60,40,4,0.85)', fg:'#ffd98a' });
        tag.position.y = 2.55; g.add(tag);
        return g;
      }

      var stationObjs = {}; // id -> {group, ring, mats:[], line}
      var pickables = [];
      LINES.forEach(function(line){
        var y = floorY[line.floor-1];
        var g = new THREE.Group(); g.position.set(line.pos[0], y, line.pos[1]);
        if (line.rot) g.rotation.y = line.rot;
        scene.add(g);
        // desk + monitor + chair
        box(2.5, 0.1, 1.1, M.desk, 0, 0.78, 0, g);
        box(0.12,0.78,0.9, M.deskLeg, -1.1, 0.39, 0, g); box(0.12,0.78,0.9, M.deskLeg, 1.1, 0.39, 0, g);
        box(0.95, 0.58, 0.06, M.dark, 0, 1.22, -0.28, g);
        var scr = box(0.88, 0.5, 0.02, new THREE.MeshStandardMaterial({ color:0x0d2233, emissive:line.color, emissiveIntensity:0.35 }), 0, 1.22, -0.24, g);
        box(0.7, 0.04, 0.3, M.dark, 0, 0.86, 0.15, g); // keyboard slab
        box(0.6, 0.5, 0.6, M.dark, 0, 0.25, 0.85, g); // chair base hint
        var robot = makeRobot(line.color); robot.position.set(0, 0.18, 0.95); robot.rotation.y = Math.PI; g.add(robot);
        // status ring on floor + beacon
        var ringM = new THREE.Mesh(new THREE.TorusGeometry(1.55, 0.06, 8, 40),
          new THREE.MeshStandardMaterial({ color: STATUS[line.status].color, emissive: STATUS[line.status].color, emissiveIntensity:0.9 }));
        ringM.rotation.x = Math.PI/2; ringM.position.y = 0.06; g.add(ringM);
        var beacon = cyl(0.05,0.05,0.5, new THREE.MeshStandardMaterial({ color: STATUS[line.status].color, emissive: STATUS[line.status].color, emissiveIntensity:1.4 }), 1.35, 1.05, -0.4, g);
        var label = textSprite(line.name, { fs:36, scale:0.0095 });
        if (line.label) label.position.set(line.label[0], line.label[1], line.label[2]);
        else label.position.set(0, 2.9, 0.4);
        g.add(label);
        g.traverse(function(o){ o.userData.lineId = line.id; if (o.isMesh) pickables.push(o); });
        stationObjs[line.id] = { group:g, ring:ringM, beacon:beacon, robot:robot, line:line };
      });
      // chairman at his desk on 3F
      var chairman = makeChairman(); chairman.position.set(-9, y3, -3.2); chairman.rotation.y = Math.PI; scene.add(chairman);
      var chairDeskBot = makeRobot(0xd9a441); chairDeskBot.visible = false; scene.add(chairDeskBot);

      /* ================= camera flights ================= */
      var flight = null;
      function flyTo(camPos, tgt, dur, done){
        flight = { p0:camera.position.clone(), p1:camPos.clone(), t0:controls.target.clone(), t1:tgt.clone(),
                   start:performance.now(), dur:(dur||1400), done:done||null };
      }
      function stationCam(line){
        var y = floorY[line.floor-1];
        return { cam: new THREE.Vector3(line.pos[0]+3.4, y+3.1, line.pos[1]+6.4),
                 tgt: new THREE.Vector3(line.pos[0], y+1.1, line.pos[1]) };
      }
      document.querySelectorAll('[data-floor]').forEach(function(b){
        b.addEventListener('click', function(){
          stopPatrol();
          var f = +b.getAttribute('data-floor');
          if (f===0) flyTo(CAM_HOME, TGT_HOME, 1300);
          else if (f===1) flyTo(new THREE.Vector3(10, 7.5, 26), new THREE.Vector3(-2, 2.5, 0), 1300);
          else if (f===2) flyTo(new THREE.Vector3(12, 15, 25), new THREE.Vector3(-2, 10, 0), 1300);
          else flyTo(new THREE.Vector3(14, 23.5, 22), new THREE.Vector3(-3, 17.5, -1), 1300);
        });
      });

      /* ================= detail card / counts ================= */
      var dcard = document.getElementById('dcard');
      function showDetail(line){
        document.getElementById('dName').textContent = line.name + ' · ' + line.zone;
        var chip = document.getElementById('dChip');
        chip.textContent = STATUS[line.status].label; chip.className = 'stchip ' + STATUS[line.status].chip;
        document.getElementById('dTask').textContent = '当前任务：' + line.task;
        document.getElementById('dBubble').textContent = '“' + line.bubble + '”';
        dcard.classList.add('show');
      }
      function refreshCounts(){
        var c = { work:0, wait:0, stuck:0, done:0 };
        LINES.forEach(function(l){ c[l.status]++; });
        document.getElementById('cAll').textContent = LINES.length;
        document.getElementById('cWork').textContent = c.work;
        document.getElementById('cWait').textContent = c.wait;
        document.getElementById('cStuck').textContent = c.stuck;
        document.getElementById('cDone').textContent = c.done;
        document.getElementById('totalLines').textContent = LINES.length;
        screenData.lines = LINES.length;
        var pending = APPROVALS.length;
        document.getElementById('apprBadge').textContent = pending;
        document.getElementById('apprCount').textContent = pending;
      }
      function setStatus(line, st){
        line.status = st;
        var o = stationObjs[line.id];
        o.ring.material.color.setHex(STATUS[st].color); o.ring.material.emissive.setHex(STATUS[st].color);
        o.beacon.material.color.setHex(STATUS[st].color); o.beacon.material.emissive.setHex(STATUS[st].color);
        refreshCounts();
      }

      /* filters */
      var curFilter = 'all';
      document.querySelectorAll('.fbtn').forEach(function(b){
        b.addEventListener('click', function(){
          curFilter = b.getAttribute('data-filter');
          document.querySelectorAll('.fbtn').forEach(function(x){ x.setAttribute('aria-pressed', x===b ? 'true':'false'); });
          LINES.forEach(function(l){
            var o = stationObjs[l.id];
            var match = (curFilter==='all' || l.status===curFilter);
            o.group.traverse(function(m){
              if (m.isMesh || m.isSprite){
                if (!m.material) return;
                if (m.material.userData._op === undefined) m.material = m.material.clone(), m.material.userData._op = m.material.opacity;
                m.material.transparent = true;
                m.material.opacity = match ? m.material.userData._op : Math.min(0.13, m.material.userData._op);
              }
            });
          });
          var first = LINES.filter(function(l){ return curFilter==='all' || l.status===curFilter; })[0];
          if (first && curFilter!=='all'){ var sc = stationCam(first); flyTo(sc.cam, sc.tgt, 1200); showDetail(first); }
        });
      });

      /* picking */
      var ray = new THREE.Raycaster(), ptr = new THREE.Vector2(), downAt = 0;
      renderer.domElement.addEventListener('pointerdown', function(){ downAt = performance.now(); });
      renderer.domElement.addEventListener('pointerup', function(e){
        if (performance.now() - downAt > 260) return; // was a drag
        var r = renderer.domElement.getBoundingClientRect();
        ptr.x = ((e.clientX - r.left)/r.width)*2 - 1; ptr.y = -((e.clientY - r.top)/r.height)*2 + 1;
        ray.setFromCamera(ptr, camera);
        var hits = ray.intersectObjects(pickables, false);
        if (hits.length){
          var id = hits[0].object.userData.lineId;
          var line = LINES.filter(function(l){ return l.id===id; })[0];
          if (line){ stopPatrol(); var sc = stationCam(line); flyTo(sc.cam, sc.tgt, 1100); showDetail(line); }
        }
      });

      /* ================= patrol ================= */
      var patrol = null;
      var patrolStat = document.getElementById('patrolStat');
      var btnPatrol = document.getElementById('btnPatrol');
      function patrolStops(){
        var stops = LINES.slice(0,6).map(function(l){ return { type:'line', line:l }; });
        stops.push({ type:'screen' });
        stops.push({ type:'spot', name:'总经理办公室', zone:'二楼 · 运营层',
          cam:new THREE.Vector3(-6, y2+3.4, 3.5), tgt:new THREE.Vector3(-12.5, y2+1.2, -5.5),
          task:'总经理办公室：大班台＋书柜墙，今日各线进度汇总放桌上待批。', bubble:'“六条线日报齐了，等董事长巡场时一并过。”' });
        stops.push({ type:'spot', name:'吧台 · 茶歇区', zone:'二楼 · 运营层',
          cam:new THREE.Vector3(-8.5, y2+3.2, 13.5), tgt:new THREE.Vector3(-16.8, y2+1, 4.75),
          task:'吧台：茶歇动线固定上二楼，员工干完一段活来这儿回血。', bubble:'“茶歇只上二楼，不在一楼大堂逗留。”' });
        stops.push({ type:'spot', name:'直播间', zone:'二楼 · 运营层',
          cam:new THREE.Vector3(1.5, y2+3, 13.5), tgt:new THREE.Vector3(-3.5, y2+1.2, 5.8),
          task:'直播间：补光环＋提词屏就位，下一场 Muse 邀请码专场待排期。', bubble:'“设备先自检，开播前再走一遍邀请码卡片。”' });
        LINES.slice(6).forEach(function(l){ stops.push({ type:'line', line:l }); });
        return stops;
      }
      function runStop(i){
        var stops = patrolStops();
        if (!patrol) return;
        if (i >= stops.length){
          patrolStat.textContent = '巡视完成，已回到三楼董事长办公室门口。';
          btnPatrol.textContent = '▶ 巡视一圈';
          flyTo(new THREE.Vector3(2, y3+4.5, 9), new THREE.Vector3(-6.5, y3+1.5, -3.5), 1500);
          patrol = null; return;
        }
        patrol.i = i;
        var s = stops[i];
        patrolStat.textContent = '巡视中 ' + (i+1) + '/' + stops.length + (s.type==='screen' ? ' · 正对大屏（停 3 秒）' : ' · ' + (s.line ? s.line.name : s.name));
        if (s.type==='spot'){
          document.getElementById('dName').textContent = s.name + ' · ' + s.zone;
          var chip2 = document.getElementById('dChip'); chip2.textContent = '巡视站点'; chip2.className = 'stchip st-work';
          document.getElementById('dTask').textContent = '当前任务：' + s.task;
          document.getElementById('dBubble').textContent = '“' + s.bubble + '”';
          dcard.classList.add('show');
          flyTo(s.cam, s.tgt, 1250);
          patrol.timer = setTimeout(function(){ runStop(i+1); }, 2400);
        } else if (s.type==='screen'){
          document.getElementById('dName').textContent = '通高大屏 · 一楼大堂后墙';
          var chip = document.getElementById('dChip'); chip.textContent = '16.9 × 7.1'; chip.className = 'stchip st-work';
          document.getElementById('dTask').textContent = '当前任务：四个主数字（今日请求 / Token 消耗 / 条线在岗 / 网关成功率）10 秒刷新，屏前挑空无遮挡。';
          document.getElementById('dBubble').textContent = '“站在屏前不用眯眼，手机竖屏截图也能读清。”';
          dcard.classList.add('show');
          flyTo(new THREE.Vector3(0, 7.6, 14.5), new THREE.Vector3(0, 8, -D/2), 1300);
          patrol.timer = setTimeout(function(){ runStop(i+1); }, 3000);
        } else {
          showDetail(s.line);
          var sc = stationCam(s.line); flyTo(sc.cam, sc.tgt, 1250);
          patrol.timer = setTimeout(function(){ runStop(i+1); }, 2400);
        }
      }
      function stopPatrol(){
        if (patrol){ clearTimeout(patrol.timer); patrol = null; btnPatrol.textContent = '▶ 巡视一圈'; patrolStat.textContent=''; }
      }
      btnPatrol.addEventListener('click', function(){
        if (patrol){ stopPatrol(); return; }
        patrol = { i:0, timer:null }; btnPatrol.textContent = '■ 停止巡视';
        // start at 3F office door, then go down
        patrolStat.textContent = '巡视中 · 从三楼董事长办公室门口出发…';
        flyTo(new THREE.Vector3(2, y3+4.5, 9), new THREE.Vector3(-6.5, y3+1.5, -3.5), 1200);
        patrol.timer = setTimeout(function(){ runStop(0); }, 1400);
      });
      document.getElementById('btnStuck').addEventListener('click', function(){
        stopPatrol();
        var stuck = LINES.filter(function(l){ return l.status==='stuck'; });
        if (!stuck.length){ patrolStat.textContent = '现在没有卡住的工位。'; return; }
        var line = stuck[0]; var sc = stationCam(line);
        flyTo(sc.cam, sc.tgt, 1200); showDetail(line);
        patrolStat.textContent = '卡点：' + line.name + '（共 ' + stuck.length + ' 处卡住）';
        var o = stationObjs[line.id]; o.ring.scale.set(1.25,1.25,1.25);
        setTimeout(function(){ o.ring.scale.set(1,1,1); }, 1600);
      });
      function showScreenDetail(){
        document.getElementById('dName').textContent = '通高大屏 · 一楼大堂后墙';
        var chip = document.getElementById('dChip'); chip.textContent = '16.9 × 7.1'; chip.className = 'stchip st-work';
        document.getElementById('dTask').textContent = '当前任务：四个主数字（今日请求 / Token 消耗 / 条线在岗 / 网关成功率）10 秒刷新，屏前挑空无遮挡。';
        document.getElementById('dBubble').textContent = '“站在屏前不用眯眼，手机竖屏截图也能读清。”';
        dcard.classList.add('show');
      }
      document.getElementById('btnScreen').addEventListener('click', function(){
        stopPatrol(); showScreenDetail();
        flyTo(new THREE.Vector3(0, 7.6, 15.5), new THREE.Vector3(0, 8, -D/2), 1300);
        patrolStat.textContent = '正对大屏：屏前挑空，四个主数字高对比。';
      });
      document.getElementById('btnTea').addEventListener('click', function(){
        stopPatrol();
        flyTo(new THREE.Vector3(-8.5, y2+3.4, 14), new THREE.Vector3(-16.8, y2+1, 4.75), 1300);
        patrolStat.textContent = '茶歇动线：固定上二楼吧台。';
        chairmanTarget = new THREE.Vector3(-15.6, y2, 4.75); chairmanMode = 'tea';
      });

      /* ================= approvals ================= */
      var apprBox = document.getElementById('apprBox'), apprList = document.getElementById('apprList');
      function renderApprovals(){
        apprList.innerHTML = '';
        if (!APPROVALS.length){ apprList.innerHTML = '<p class="empty">没有待拍板事项，都处理完了。</p>'; return; }
        APPROVALS.forEach(function(a, idx){
          var row = document.createElement('div'); row.className = 'appritem';
          var t = document.createElement('div'); t.className = 't';
          t.innerHTML = '<b></b><span></span>';
          t.querySelector('b').textContent = a.title + (a.deferred ? '（已延后）' : ''); t.querySelector('span').textContent = a.desc;
          var ok = document.createElement('button'); ok.className='ok'; ok.textContent = '批准';
          var later = document.createElement('button'); later.textContent = '稍后';
          ok.addEventListener('click', function(){
            var line = LINES.filter(function(l){ return l.id===a.lineId; })[0];
            if (line){ line.task = '已获批准，正在执行中。'; line.bubble = '收到，马上推进，有结果第一时间回执。'; setStatus(line, 'work'); showDetail(line); }
            APPROVALS.splice(idx,1); renderApprovals(); refreshCounts();
          });
          later.addEventListener('click', function(){
            a.deferred = true; renderApprovals(); refreshCounts();
            apprBox.classList.remove('show');
            patrolStat.textContent = '「' + a.title + '」已延后，仍留在等你拍板清单里。';
          });
          row.appendChild(t); row.appendChild(ok); row.appendChild(later); apprList.appendChild(row);
        });
      }
      document.getElementById('btnAppr').addEventListener('click', function(){ apprBox.classList.toggle('show'); });
      renderApprovals(); refreshCounts();

      /* ================= chairman walk ================= */
      var route = [
        new THREE.Vector3(-4, y3, -1), new THREE.Vector3(6, y3, 2), new THREE.Vector3(15.5, y3, 0),
        new THREE.Vector3(16.5, y2, 0), new THREE.Vector3(6, y2, 4), new THREE.Vector3(-11, y2, 5.5),
        new THREE.Vector3(-16.5, y1, 0), new THREE.Vector3(-8, y1, 5.5), new THREE.Vector3(0, y1, 8.5),
        new THREE.Vector3(0, y1, -2), new THREE.Vector3(10, y1, 5.5), new THREE.Vector3(16.5, y1, 0),
        new THREE.Vector3(16.5, y2, 0), new THREE.Vector3(10, y3, 2)
      ];
      var routeIdx = 0, chairmanTarget = route[0].clone(), chairmanMode = 'route';
      chairman.position.copy(route[route.length-1]);
      function stepChairman(dt, t){
        var target = chairmanMode==='tea' ? chairmanTarget : route[routeIdx];
        var dx = target.x - chairman.position.x, dy = target.y - chairman.position.y, dz = target.z - chairman.position.z;
        var dist = Math.sqrt(dx*dx + dz*dz);
        var speed = 2.6;
        if (dist < 0.25){
          if (chairmanMode==='tea'){ chairmanMode='route'; }
          else routeIdx = (routeIdx+1) % route.length;
          return;
        }
        var vx = dx/dist*speed*dt, vz = dz/dist*speed*dt;
        chairman.position.x += vx; chairman.position.z += vz;
        chairman.position.y += (target.y - chairman.position.y) * Math.min(1, dt*1.6);
        chairman.rotation.y = Math.atan2(dx, dz);
        var sw = Math.sin(t*9)*0.35;
        chairman.userData.armL.rotation.x = sw; chairman.userData.armR.rotation.x = -sw;
        chairman.userData.legL.rotation.x = -sw*0.8; chairman.userData.legR.rotation.x = sw*0.8;
        chairman.position.y += 0; // bob handled by leg swing
      }

      /* ================= 10s refresh ================= */
      var screenClockText = '';
      function tickClock(){
        var d = new Date();
        var hh = String(d.getHours()).padStart(2,'0'), mm = String(d.getMinutes()).padStart(2,'0'), ss = String(d.getSeconds()).padStart(2,'0');
        var y = d.getFullYear(), mo = String(d.getMonth()+1).padStart(2,'0'), da = String(d.getDate()).padStart(2,'0');
        var wk = ['周日','周一','周二','周三','周四','周五','周六'][d.getDay()];
        screenClockText = y + '-' + mo + '-' + da + ' ' + wk + ' ' + hh + ':' + mm + ':' + ss;
        document.getElementById('clock').textContent = hh + ':' + mm;
      }
      tickClock();
      setInterval(function(){
        tickClock();
        drawScreen();
      }, 1000);
      setInterval(function(){
        screenData.req += Math.floor(18 + Math.random()*60);
        screenData.tokens += Math.random()*0.03;
        screenData.ok = 98.9 + Math.random()*1.0;
        drawScreen();
      }, 10000);

      /* ================= loop / resize ================= */
      function resize(){
        var w = stage.clientWidth, h = stage.clientHeight;
        renderer.setSize(w, h); camera.aspect = w/h; camera.updateProjectionMatrix();
      }
      window.addEventListener('resize', resize); resize();
      var clockT = new THREE.Clock();
      var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      function animate(){
        requestAnimationFrame(animate);
        try {
          var dt = Math.min(clockT.getDelta(), 0.05), t = clockT.elapsedTime;
          if (flight){
            var k = Math.min(1, (performance.now()-flight.start)/flight.dur);
            var e = k<0.5 ? 2*k*k : 1-Math.pow(-2*k+2,2)/2;
            camera.position.lerpVectors(flight.p0, flight.p1, e);
            controls.target.lerpVectors(flight.t0, flight.t1, e);
            if (k>=1){ var d = flight.done; flight = null; if (d) d(); }
          }
          // robot idle: gentle head bob + beacon pulse
          LINES.forEach(function(l, i){
            var o = stationObjs[l.id];
            if (!reduced){ o.robot.position.y = 0.18 + Math.sin(t*1.6 + i*1.3)*0.02; o.robot.rotation.z = Math.sin(t*0.9 + i)*0.02; }
            var p = 0.85 + Math.sin(t*2.4 + i*2.0)*0.3;
            o.beacon.material.emissiveIntensity = p + 0.6;
          });
          if (!reduced) stepChairman(dt, t);
          controls.update();
          renderer.render(scene, camera);
        } catch(err){
          errbox.style.display='block'; errbox.textContent = '渲染错误：' + err.message;
        }
      }
      animate();
    })();
