/// <reference types="vite/client" />
declare const wx: any;

export interface RequestOptions {
  path: string;
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  data?: Record<string, any>;
}

const TRANSPORT = import.meta.env.VITE_TRANSPORT || "http";
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const CLOUD_ENV = import.meta.env.VITE_CLOUD_ENV || "";
const CLOUD_SERVICE = import.meta.env.VITE_CLOUD_SERVICE || "family-kitchen-backend";
const DEV_OPENID = import.meta.env.VITE_DEV_OPENID || "dev-admin-openid";

let cloudInitialized = false;

function ensureWeChatCloud() {
  if (cloudInitialized || typeof wx === "undefined" || !wx.cloud) return;
  wx.cloud.init({ env: CLOUD_ENV, traceUser: true });
  cloudInitialized = true;
}

export async function apiRequest<T = any>(options: RequestOptions): Promise<T> {
  const method = options.method || "GET";

  // WeChat Mini Program CloudRun zero-domain transport
  if (TRANSPORT === "cloudrun") {
    if (typeof wx === "undefined" || !wx.cloud?.callContainer) {
      const msg = "微信云能力不可用（请升级小程序基础库至 2.23.0+）";
      console.error("[apiRequest]", msg);
      return Promise.reject({ statusCode: 0, message: msg });
    }
    ensureWeChatCloud();
    return new Promise<T>((resolve, reject) => {
      const reqPayload: Record<string, any> = {
        config: { env: CLOUD_ENV },
        path: options.path,
        method,
        header: {
          "X-WX-SERVICE": CLOUD_SERVICE,
          "content-type": "application/json",
        },
        // WeChat official wx.cloud.callContainer maximum timeout is 15000ms
        timeout: 15000,
        success(res: any) {
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(res.data as T);
          } else {
            const msg = res.data?.detail || `请求失败 (${res.statusCode})`;
            console.error("[callContainer HTTP error]", options.path, res.statusCode, res.data);
            reject({ statusCode: res.statusCode, message: msg });
          }
        },
        fail(err: any) {
          console.error("[callContainer fail]", options.path, err);
          reject({
            statusCode: 0,
            message: err?.errMsg || (err?.errCode ? `云托管调用失败 (${err.errCode})` : "云托管网络异常"),
          });
        },
      };
      if (options.data !== undefined) {
        reqPayload.data = options.data;
      }
      wx.cloud.callContainer(reqPayload);
    });
  }

  // Standard HTTP transport (local development & H5)
  const devOpenId = uni.getStorageSync("dev_openid") || DEV_OPENID;
  return new Promise<T>((resolve, reject) => {
    uni.request({
      url: `${API_BASE_URL}${options.path}`,
      method,
      data: options.data,
      header: {
        "content-type": "application/json",
        "x-dev-openid": devOpenId,
      },
      timeout: 120000,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as T);
        } else {
          const detail = (res.data as any)?.detail || `请求失败 (${res.statusCode})`;
          reject({ statusCode: res.statusCode, message: detail });
        }
      },
      fail(err) {
        reject({ statusCode: 0, message: err.errMsg || "网络连接失败" });
      },
    });
  });
}
