// Hand-written copy of the records in src/dpconfig/entrypoints/core_process/protocol.py
// (PROTOCOL 1), only what slice 4.1 uses.
// TODO(F2 phase 3 PR 2): import these from app/src/generated/core-protocol.ts once the
// generated types land, and delete this file.

export const PROTOCOL = 1;

export type DeviceModel = 'unknown' | 'pro' | 'dp20';
export type ConnectionKind = 'none' | 'local_dir' | 'usb_drive' | 'hid';
export type ErrorCode = 'refused' | 'no_hello' | 'bad_message' | 'internal';

export interface Hello {
  type: 'hello';
  protocol: number;
}

export interface GetState {
  name: 'get_state';
}

export type Command = GetState;

export interface CommandMessage {
  type: 'cmd';
  id: number;
  command: Command;
}

export type ClientMessage = Hello | CommandMessage;

export interface HelloReply {
  type: 'hello';
  protocol: number;
  accepted: boolean;
  pid: number;
  frozen: boolean;
}

export interface State {
  type: 'state';
  version: number;
  operation: string | null;
  unsaved: boolean;
  root_path: string;
  device_model: DeviceModel;
  connection: ConnectionKind;
  profile_names: string[];
}

export interface ErrorInfo {
  code: ErrorCode;
  message: string;
}

export interface Reply {
  type: 'reply';
  id: number;
  ok: boolean;
  error?: ErrorInfo | null;
}

export interface ErrorMessage {
  type: 'error';
  error: ErrorInfo;
}

export type CoreMessage = HelloReply | State | Reply | ErrorMessage;
