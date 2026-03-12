declare namespace BunTypes {
  interface SpawnOptions {
    cwd?: string;
    env?: Record<string, string | undefined>;
    stdin?: "ignore";
    stdout?: "pipe";
    stderr?: "pipe";
  }

  interface Subprocess {
    stdout: unknown;
    stderr: unknown;
    exited: Promise<number>;
    kill(signal?: string): void;
  }
}

declare const Bun: {
  spawn(command: string[], options?: BunTypes.SpawnOptions): BunTypes.Subprocess;
};

declare module "bun" {
  export interface SQLConnectOptions {
    application_name?: string;
    options?: string;
  }

  export interface SQLOptions {
    adapter?: "postgres" | "mysql" | "mariadb";
    connection?: SQLConnectOptions;
    connectionTimeout?: number;
    idleTimeout?: number;
    max?: number;
    maxLifetime?: number;
    prepare?: boolean;
    ssl?: boolean | "prefer" | "require" | "verify-ca" | "verify-full";
    tls?: boolean | object | null;
  }

  export interface SQLResultRow {
    [key: string]: unknown;
  }

  export interface ReservedSQL {
    <TRow extends SQLResultRow = SQLResultRow>(
      strings: TemplateStringsArray,
      ...values: unknown[]
    ): Promise<TRow[]>;
    release(): void;
  }

  export interface SQLInstance {
    <TRow extends SQLResultRow = SQLResultRow>(
      strings: TemplateStringsArray,
      ...values: unknown[]
    ): Promise<TRow[]>;
    close(options?: { timeout: number }): Promise<void>;
    connect(): Promise<SQLInstance>;
    reserve(): Promise<ReservedSQL>;
    options: Record<string, unknown>;
  }

  export const SQL: {
    new (url?: string, options?: SQLOptions): SQLInstance;
  };
}
