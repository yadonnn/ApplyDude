/**
 * boundingBox.js
 * ─────────────────────────────────────────────────────────────────────
 * domUtils.js에서 추출한 "좌표 기반 bounding box + 스크린샷 렌더링" 전용 모듈.
 *
 * 사용법 (Playwright):
 *   const js = fs.readFileSync('boundingBox.js', 'utf-8');
 *   await page.evaluate(js);
 *
 *   // 요소 발견 + 바운딩 박스 그리기
 *   await page.evaluate(() => drawBoundingBoxes(elements));
 *
 *   // 스크린샷 촬영
 *   await page.screenshot({ path: 'tagged.png', fullPage: true });
 *
 *   // 바운딩 박스 제거
 *   await page.evaluate(() => removeBoundingBoxes());
 * ─────────────────────────────────────────────────────────────────────
 */

// ===================================================================
// 1. Rect — 좌표 사각형 유틸리티
// ===================================================================
class Rect {
	/** top-left (x1,y1), bottom-right (x2,y2) 로 rect 생성 */
	static create(x1, y1, x2, y2) {
		return {
			bottom: y2,
			top: y1,
			left: x1,
			right: x2,
			width: x2 - x1,
			height: y2 - y1,
		};
	}

	static copy(rect) {
		return {
			bottom: rect.bottom,
			top: rect.top,
			left: rect.left,
			right: rect.right,
			width: rect.width,
			height: rect.height,
		};
	}

	/** rect를 (x, y) 만큼 이동 */
	static translate(rect, x, y) {
		if (x == null) x = 0;
		if (y == null) y = 0;
		return {
			bottom: rect.bottom + y,
			top: rect.top + y,
			left: rect.left + x,
			right: rect.right + x,
			width: rect.width,
			height: rect.height,
		};
	}

	/** 두 rect가 겹치는지 판별 */
	static intersects(rect1, rect2) {
		return (
			rect1.right > rect2.left &&
			rect1.left < rect2.right &&
			rect1.bottom > rect2.top &&
			rect1.top < rect2.bottom
		);
	}

	static equals(rect1, rect2) {
		for (const property of ["top", "bottom", "left", "right", "width", "height"]) {
			if (rect1[property] !== rect2[property]) return false;
		}
		return true;
	}
}

// ===================================================================
// 2. DomUtils — 요소의 가시 영역(visible rect) 계산
// ===================================================================
class DomUtils {
	static visibleClientRectCache = new WeakMap();

	/** rect를 뷰포트 안으로 자르기. 보이지 않으면 null 반환 */
	static cropRectToVisible(rect) {
		const bounded = Rect.create(
			Math.max(rect.left, 0),
			Math.max(rect.top, 0),
			rect.right,
			rect.bottom
		);
		if (bounded.top >= window.innerHeight - 4 || bounded.left >= window.innerWidth - 4) {
			return null;
		}
		return bounded;
	}

	/**
	 * 요소의 보이는 ClientRect를 반환.
	 * - 캐시 활용하여 성능 최적화
	 * - testChildren=true 이면 자식 요소까지 탐색
	 */
	static getVisibleClientRect(element, testChildren = false) {
		const cacheKey = `${testChildren}`;
		if (DomUtils.visibleClientRectCache.has(element)) {
			const elementCache = DomUtils.visibleClientRectCache.get(element);
			if (elementCache.has(cacheKey)) return elementCache.get(cacheKey);
		}

		let clientRect;
		const clientRects = (() => {
			const result = [];
			for (clientRect of element.getClientRects()) {
				result.push(Rect.copy(clientRect));
			}
			return result;
		})();

		let isInlineZeroHeight = function () {
			const cs = _getComputedStyle(element, null);
			const val =
				0 === cs?.getPropertyValue("display").indexOf("inline") &&
				cs?.getPropertyValue("font-size") === "0px";
			isInlineZeroHeight = () => val;
			return val;
		};

		let result = null;
		for (clientRect of clientRects) {
			let computedStyle;
			if ((clientRect.width === 0 || clientRect.height === 0) && testChildren) {
				for (const child of Array.from(element.children)) {
					computedStyle = _getComputedStyle(child, null);
					if (!computedStyle) continue;
					const position = computedStyle.getPropertyValue("position");
					if (
						computedStyle.getPropertyValue("float") === "none" &&
						!["absolute", "fixed"].includes(position) &&
						!(clientRect.height === 0 && isInlineZeroHeight() &&
							0 === computedStyle.getPropertyValue("display").indexOf("inline"))
					) continue;
					const childRect = this.getVisibleClientRect(child, true);
					if (!childRect || childRect.width < 3 || childRect.height < 3) continue;
					result = childRect;
					break;
				}
				if (result) break;
			} else {
				clientRect = this.cropRectToVisible(clientRect);
				if (!clientRect || clientRect.width < 3 || clientRect.height < 3) continue;
				computedStyle = _getComputedStyle(element, null);
				if (!computedStyle) continue;
				if (computedStyle.getPropertyValue("visibility") !== "visible") continue;
				result = clientRect;
				break;
			}
		}

		if (!DomUtils.visibleClientRectCache.has(element)) {
			DomUtils.visibleClientRectCache.set(element, new Map());
		}
		DomUtils.visibleClientRectCache.get(element).set(cacheKey, result);
		return result;
	}

	static clearVisibleClientRectCache() {
		DomUtils.visibleClientRectCache = new WeakMap();
	}

	/** 뷰포트 좌상단 좌표 보정값 */
	static getViewportTopLeft() {
		const box = document.documentElement;
		const style = getComputedStyle(box);
		const rect = box.getBoundingClientRect();
		if (style && style.position === "static" && !/content|paint|strict/.test(style.contain || "")) {
			return {
				top: -rect.top + parseInt(style.marginTop),
				left: -rect.left + parseInt(style.marginLeft),
			};
		} else {
			return {
				top: -rect.top - box.clientTop,
				left: -rect.left - box.clientLeft,
			};
		}
	}
}

// ===================================================================
// 3. QuadTreeNode — 겹침 탐색용 쿼드트리
// ===================================================================
class QuadTreeNode {
	constructor(bounds, maxElements = 10, maxDepth = 4) {
		this.bounds = bounds;
		this.maxElements = maxElements;
		this.maxDepth = maxDepth;
		this.elements = [];
		this.children = null;
		this.depth = 0;
	}

	insert(element) {
		if (!this.contains(element.rect)) return false;
		if (this.children === null && this.elements.length < this.maxElements) {
			this.elements.push(element);
			return true;
		}
		if (this.children === null) this.subdivide();
		for (const child of this.children) {
			if (child.insert(element)) return true;
		}
		this.elements.push(element);
		return true;
	}

	subdivide() {
		const { x, y } = this.bounds;
		const w = this.bounds.width / 2;
		const h = this.bounds.height / 2;
		this.children = [
			new QuadTreeNode({ x, y, width: w, height: h }, this.maxElements, this.maxDepth),
			new QuadTreeNode({ x: x + w, y, width: w, height: h }, this.maxElements, this.maxDepth),
			new QuadTreeNode({ x, y: y + h, width: w, height: h }, this.maxElements, this.maxDepth),
			new QuadTreeNode({ x: x + w, y: y + h, width: w, height: h }, this.maxElements, this.maxDepth),
		];
		for (const child of this.children) child.depth = this.depth + 1;
	}

	contains(rect) {
		return (
			rect.left >= this.bounds.x &&
			rect.right <= this.bounds.x + this.bounds.width &&
			rect.top >= this.bounds.y &&
			rect.bottom <= this.bounds.y + this.bounds.height
		);
	}

	query(rect) {
		const result = [];
		this.queryRecursive(rect, result);
		return result;
	}

	queryRecursive(rect, result) {
		if (!this.intersects(rect)) return;
		result.push(...this.elements);
		if (this.children) {
			for (const child of this.children) child.queryRecursive(rect, result);
		}
	}

	intersects(rect) {
		return (
			rect.left < this.bounds.x + this.bounds.width &&
			rect.right > this.bounds.x &&
			rect.top < this.bounds.y + this.bounds.height &&
			rect.bottom > this.bounds.y
		);
	}
}

// ===================================================================
// 4. 헬퍼 함수들
// ===================================================================

/** getComputedStyle 안전 래퍼 */
function _getComputedStyle(element, pseudo) {
	return element.ownerDocument?.defaultView
		? element.ownerDocument.defaultView.getComputedStyle(element, pseudo)
		: undefined;
}

/**
 * unique_id 속성으로 DOM 요소 찾기.
 * element 객체: { id: "xxx", shadowHost?: "yyy" }
 */
function getDOMElementBySkyvernElement(elementObj) {
	if (elementObj.shadowHost) {
		const host = document.querySelector(`[unique_id="${elementObj.shadowHost}"]`);
		if (!host) return null;
		return host.shadowRoot.querySelector(`[unique_id="${elementObj.id}"]`);
	}
	return document.querySelector(`[unique_id="${elementObj.id}"]`);
}

// ===================================================================
// 5. 바운딩 박스 렌더링 핵심 함수
// ===================================================================

/** 겹치는 요소들을 그룹으로 묶기 (QuadTree O(n log n)) */
function groupElementsVisually(elements) {
	const validElements = elements.filter((e) => e.rect);
	if (validElements.length === 0) return [];

	const bounds = calculateBounds(validElements);
	const quadTree = new QuadTreeNode(bounds);
	validElements.forEach((el) => quadTree.insert(el));

	const groups = [];
	const processed = new Set();

	for (const element of validElements) {
		if (processed.has(element)) continue;
		const group = { elements: [element], rect: null };
		processed.add(element);
		const overlapping = findOverlappingElements(element, validElements, quadTree, processed);
		for (const o of overlapping) {
			group.elements.push(o);
			processed.add(o);
		}
		group.rect = createRectangleForGroup(group);
		groups.push(group);
	}
	return groups;
}

function calculateBounds(elements) {
	const rects = elements.map((el) => el.rect);
	return {
		x: Math.min(...rects.map((r) => r.left)),
		y: Math.min(...rects.map((r) => r.top)),
		width: Math.max(...rects.map((r) => r.right)) - Math.min(...rects.map((r) => r.left)),
		height: Math.max(...rects.map((r) => r.bottom)) - Math.min(...rects.map((r) => r.top)),
	};
}

function findOverlappingElements(element, allElements, quadTree, processed) {
	const result = [];
	const queue = [element];
	while (queue.length > 0) {
		const current = queue.shift();
		const nearby = quadTree.query(current.rect);
		for (const n of nearby) {
			if (!processed.has(n) && n !== current && Rect.intersects(current.rect, n.rect)) {
				result.push(n);
				processed.add(n);
				queue.push(n);
			}
		}
	}
	return result;
}

function createRectangleForGroup(group) {
	const rects = group.elements.map((e) => e.rect);
	return Rect.create(
		Math.min(...rects.map((r) => r.left)),
		Math.min(...rects.map((r) => r.top)),
		Math.max(...rects.map((r) => r.right)),
		Math.max(...rects.map((r) => r.bottom))
	);
}

// ===================================================================
// 6. 힌트 마커 (라벨 + 파란 테두리) DOM 생성
// ===================================================================

let _currentZIndex = 2147483000;

/**
 * 그룹별 힌트 마커 + 바운딩 박스 div 생성.
 * 인터랙터블 요소의 id를 라벨 텍스트로 표시.
 */
function createHintMarkersForGroups(groups) {
	if (groups.length === 0) return [];

	const markers = groups
		.filter((g) => g.elements.some((e) => e.interactable))
		.map((g) => createHintMarkerForGroup(g));

	for (const marker of markers) {
		let labelText = "";
		for (const el of marker.group.elements) {
			if (el.interactable) { labelText = el.id; break; }
		}
		marker.hintString = labelText;
		try {
			marker.element.innerHTML = labelText;
		} catch (e) {
			if (typeof trustedTypes !== "undefined") {
				try {
					const policy = trustedTypes.createPolicy("hint-policy", { createHTML: (s) => s });
					marker.element.innerHTML = policy.createHTML(labelText.toUpperCase());
				} catch (_) { }
			}
		}
	}
	return markers;
}

/**
 * 단일 그룹에 대해 라벨 div + 바운딩 박스 div 생성.
 * - 라벨: 노란색 배경, 그룹 좌상단에 위치
 * - 바운딩 박스: 파란색 2px 테두리
 */
function createHintMarkerForGroup(group) {
	const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
	const scrollLeft = window.pageXOffset || document.documentElement.scrollLeft;

	// 라벨 div
	const el = document.createElement("div");
	el.style.position = "absolute";
	el.style.left = group.rect.left + scrollLeft + "px";
	el.style.top = group.rect.top + scrollTop + "px";
	el.style.zIndex = _currentZIndex;
	el.style.background = "yellow";
	el.style.color = "black";
	el.style.fontSize = "11px";
	el.style.fontWeight = "bold";
	el.style.padding = "1px 3px";
	el.style.borderRadius = "2px";
	el.style.pointerEvents = "none";

	// 바운딩 박스 div
	const box = document.createElement("div");
	box.style.position = "absolute";
	box.style.left = group.rect.left + scrollLeft + "px";
	box.style.top = group.rect.top + scrollTop + "px";
	box.style.width = group.rect.width + "px";
	box.style.height = group.rect.height + "px";
	box.style.border = "2px solid blue";
	box.style.pointerEvents = "none";
	box.style.zIndex = _currentZIndex++;

	return { element: el, boundingBox: box, group };
}

// ===================================================================
// 7. 페이지에 바운딩 박스 추가 / 제거
// ===================================================================

function addHintMarkersToPage(hintMarkers) {
	const container = document.createElement("div");
	container.id = "boundingBoxContainer";
	for (const m of hintMarkers) {
		container.appendChild(m.element);
		container.appendChild(m.boundingBox);
	}
	document.documentElement.appendChild(container);
}

/** 페이지에서 바운딩 박스 컨테이너 제거 */
function removeBoundingBoxes() {
	const container = document.querySelector("#boundingBoxContainer");
	if (container) container.remove();
}

// ===================================================================
// 8. 메인 진입점: drawBoundingBoxes
// ===================================================================

/**
 * elements 배열을 받아서 각 요소의 좌표(rect)를 계산하고,
 * 페이지에 파란색 바운딩 박스 + 라벨을 렌더링한다.
 *
 * @param {Array} elements - 각 요소 객체. 필수 필드:
 *   - id: string (unique_id)
 *   - interactable: boolean
 *   - shadowHost?: string (선택)
 *
 * 사용 예시:
 *   const elements = [
 *     { id: "a01", interactable: true },
 *     { id: "a02", interactable: true },
 *   ];
 *   drawBoundingBoxes(elements);
 */
function drawBoundingBoxes(elements) {
	DomUtils.clearVisibleClientRectCache();
	elements.forEach((element) => {
		const dom = getDOMElementBySkyvernElement(element);
		element.rect = dom ? DomUtils.getVisibleClientRect(dom, true) : null;
	});
	const groups = groupElementsVisually(elements);
	const markers = createHintMarkersForGroups(groups);
	addHintMarkersToPage(markers);
	DomUtils.clearVisibleClientRectCache();
}

/**
 * ──────────────────────────────────────────────────────────────────
 * 간편 사용 함수: CSS 셀렉터 배열로부터 바운딩 박스를 그린다.
 *
 * @param {string[]} selectors - CSS 셀렉터 배열
 *
 * 사용 예시 (Playwright):
 *   await page.evaluate((selectors) => drawBoxesBySelectors(selectors),
 *     ['input[name="email"]', 'button[type="submit"]']
 *   );
 *   await page.screenshot({ path: 'tagged.png', fullPage: true });
 *   await page.evaluate(() => removeBoundingBoxes());
 * ──────────────────────────────────────────────────────────────────
 */
function drawBoxesBySelectors(selectors) {
	let counter = 0;
	const elements = selectors
		.map((sel) => {
			const dom = document.querySelector(sel);
			if (!dom) return null;
			const uid = `box_${counter++}`;
			dom.setAttribute("unique_id", uid);
			return { id: uid, interactable: true };
		})
		.filter(Boolean);
	drawBoundingBoxes(elements);
	return elements.length;
}

/**
 * ──────────────────────────────────────────────────────────────────
 * 간편 사용 함수: 좌표 배열로부터 직접 바운딩 박스를 그린다.
 *
 * @param {Array<{label: string, x: number, y: number, width: number, height: number}>} boxes
 *
 * 사용 예시 (Playwright):
 *   await page.evaluate((boxes) => drawBoxesByCoords(boxes), [
 *     { label: "이름", x: 100, y: 200, width: 200, height: 30 },
 *     { label: "이메일", x: 100, y: 250, width: 200, height: 30 },
 *   ]);
 *   await page.screenshot({ path: 'tagged.png', fullPage: true });
 *   await page.evaluate(() => removeBoundingBoxes());
 * ──────────────────────────────────────────────────────────────────
 */
function drawBoxesByCoords(boxes) {
	const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
	const scrollLeft = window.pageXOffset || document.documentElement.scrollLeft;

	const container = document.createElement("div");
	container.id = "boundingBoxContainer";

	let zIndex = 2147483000;

	for (const box of boxes) {
		// 라벨
		const label = document.createElement("div");
		label.style.position = "absolute";
		label.style.left = (box.x + scrollLeft) + "px";
		label.style.top = (box.y + scrollTop) + "px";
		label.style.zIndex = zIndex;
		label.style.background = "yellow";
		label.style.color = "black";
		label.style.fontSize = "11px";
		label.style.fontWeight = "bold";
		label.style.padding = "1px 3px";
		label.style.borderRadius = "2px";
		label.style.pointerEvents = "none";
		label.textContent = box.label || "";

		// 바운딩 박스
		const rect = document.createElement("div");
		rect.style.position = "absolute";
		rect.style.left = (box.x + scrollLeft) + "px";
		rect.style.top = (box.y + scrollTop) + "px";
		rect.style.width = box.width + "px";
		rect.style.height = box.height + "px";
		rect.style.border = "2px solid blue";
		rect.style.pointerEvents = "none";
		rect.style.zIndex = zIndex++;

		container.appendChild(label);
		container.appendChild(rect);
	}

	document.documentElement.appendChild(container);
	return boxes.length;
}

// ===================================================================
// 9. 스크롤 유틸리티 — 분할 스크린샷 지원
// ===================================================================

/** 페이지가 스크롤 가능한지 판별 */
function isWindowScrollable() {
	const body = document.body;
	const html = document.documentElement;
	if (!body || !html) return false;

	const bodyStyle = _getComputedStyle(body, null);
	const htmlStyle = _getComputedStyle(html, null);
	const bodyOverflow = bodyStyle?.overflow;
	const htmlOverflow = htmlStyle?.overflow;

	if (bodyOverflow === "hidden" || htmlOverflow === "hidden") return false;
	return html.scrollHeight > window.innerHeight;
}

/** 현재 스크롤 정보 반환 */
function getScrollInfo() {
	return {
		scrollX: window.scrollX,
		scrollY: window.scrollY,
		scrollWidth: document.documentElement.scrollWidth,
		scrollHeight: document.documentElement.scrollHeight,
		viewportWidth: window.innerWidth,
		viewportHeight: window.innerHeight,
	};
}

/** 페이지 최상단으로 스크롤 */
function scrollToTop() {
	if (typeof window.scroll === "function") {
		window.scroll({ left: 0, top: 0, behavior: "instant" });
	} else if (typeof window.scrollTo === "function") {
		window.scrollTo({ left: 0, top: 0, behavior: "instant" });
	}
	return window.scrollY;
}

/**
 * 뷰포트 높이 - overlap 만큼 아래로 스크롤.
 * @param {number} overlap - 겹침 픽셀 (기본 200)
 * @returns {number} 스크롤 후 scrollY
 */
function scrollToNextPage(overlap) {
	if (overlap == null) overlap = 200;
	window.scrollBy({
		left: 0,
		top: window.innerHeight - overlap,
		behavior: "instant",
	});
	return window.scrollY;
}

/** 특정 좌표로 스크롤 */
function scrollToXY(x, y) {
	if (typeof window.scroll === "function") {
		window.scroll({ left: x, top: y, behavior: "instant" });
	} else if (typeof window.scrollTo === "function") {
		window.scrollTo({ left: x, top: y, behavior: "instant" });
	}
}
