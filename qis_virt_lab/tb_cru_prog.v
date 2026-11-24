// tb_cru_prog.v — cru_chip 全芯片 **可装载程序** harness
// 程序来源: cru_prog.mem (每行 32-bit hex, 编码:
//   [1:0]=family [4:2]=subclass [12:5]=opA [20:13]=opB [28:21]=opC
//   0xFFFFFFFF = 程序结束哨兵)
// 每条指令: direct_inst 脉冲 → 等待 chip_done (≤120 cyc) → 流水线排空
// 输出: "RESULT: n_insts=.. cycles=.. fails=.. status=0x.. result=0x.." (供 Python 解析)
`timescale 1ns/1ps

module tb_cru_prog;

    reg clk = 0;
    reg rst_n = 0;

    reg        direct_inst_valid;
    reg  [1:0] direct_inst_family;
    reg  [2:0] direct_inst_subclass;
    reg  [7:0] direct_inst_opA;
    reg  [7:0] direct_inst_opB;
    reg  [7:0] direct_inst_opC;

    reg  [1:0] qis_prefix;
    reg        qis_valid;
    wire       qis_ready;
    reg  [47:0] emram_addr;
    reg  [63:0] emram_wdata;
    wire [63:0] emram_rdata;
    reg         emram_read;
    reg         emram_write;
    reg  [7:0]  spatial_entropy;
    reg  [7:0]  temporal_entropy;
    reg  [7:0]  modal_entropy;
    reg  [15:0] psi_re_in [0:15];
    reg  [15:0] psi_im_in [0:15];
    reg  [4:0]  node_x;
    reg  [4:0]  node_y;
    reg         noc_send_en;
    reg  [5:0]  noc_dest_x;
    reg  [5:0]  noc_dest_y;
    reg  [15:0] noc_flit_in [0:4];
    reg  [4:0]  noc_flit_valid;
    wire [4:0]  noc_flit_ready;
    wire [15:0] noc_flit_out [0:4];
    wire [4:0]  noc_flit_out_valid;
    reg  [4:0]  noc_flit_out_ready;

    wire [63:0] chip_result;
    wire        chip_done;
    wire [7:0]  chip_status;

    cru_chip u_chip (
        .clk(clk), .rst_n(rst_n),
        .qis_prefix(qis_prefix), .qis_valid(qis_valid), .qis_ready(qis_ready),
        .direct_inst_valid(direct_inst_valid),
        .direct_inst_family(direct_inst_family),
        .direct_inst_subclass(direct_inst_subclass),
        .direct_inst_opA(direct_inst_opA),
        .direct_inst_opB(direct_inst_opB),
        .direct_inst_opC(direct_inst_opC),
        .emram_addr(emram_addr), .emram_wdata(emram_wdata), .emram_rdata(emram_rdata),
        .emram_read(emram_read), .emram_write(emram_write),
        .spatial_entropy(spatial_entropy), .temporal_entropy(temporal_entropy),
        .modal_entropy(modal_entropy),
        .psi_re_in(psi_re_in), .psi_im_in(psi_im_in),
        .node_x(node_x), .node_y(node_y),
        .noc_send_en(noc_send_en), .noc_dest_x(noc_dest_x), .noc_dest_y(noc_dest_y),
        .noc_flit_in(noc_flit_in), .noc_flit_valid(noc_flit_valid),
        .noc_flit_ready(noc_flit_ready),
        .noc_flit_out(noc_flit_out), .noc_flit_out_valid(noc_flit_out_valid),
        .noc_flit_out_ready(noc_flit_out_ready),
        .chip_result(chip_result), .chip_done(chip_done), .chip_status(chip_status)
    );

    always #5 clk = ~clk;

    integer i, n_insts, dly, total_cycles, fails;
    integer inst_cycles;
    reg [31:0] prog_mem [0:255];
    reg [31:0] w;
    reg [1:0] fam;
    reg [2:0] sub;
    reg [7:0] opA, opB, opC;

    task send_inst;
        begin
            direct_inst_valid    = 1;
            direct_inst_family   = fam;
            direct_inst_subclass = sub;
            direct_inst_opA      = opA;
            direct_inst_opB      = opB;
            direct_inst_opC      = opC;
            @(posedge clk);
            #1;
            direct_inst_valid = 0;
            @(posedge clk);
        end
    endtask

    task wait_done;
        begin
            dly = 0;
            while (!chip_done && dly < 120) begin
                @(posedge clk);
                dly = dly + 1;
            end
            while (u_chip.pipeline_st != 0 && dly < 160) begin
                @(posedge clk);
                dly = dly + 1;
            end
        end
    endtask

    initial begin
        direct_inst_valid = 0; direct_inst_family = 0; direct_inst_subclass = 0;
        direct_inst_opA = 0; direct_inst_opB = 0; direct_inst_opC = 0;
        qis_prefix = 0; qis_valid = 0;
        emram_addr = 0; emram_wdata = 0; emram_read = 0; emram_write = 0;
        spatial_entropy = 8'd64; temporal_entropy = 8'd64; modal_entropy = 8'd64;
        node_x = 4; node_y = 4;
        noc_send_en = 0; noc_dest_x = 0; noc_dest_y = 0;
        noc_flit_valid = 5'b00000; noc_flit_out_ready = 5'b11111;
        for (i = 0; i < 5; i = i + 1) noc_flit_in[i] = 16'd0;
        for (i = 0; i < 16; i = i + 1) begin
            psi_re_in[i] = 16'h0080 + (i * 16);
            psi_im_in[i] = 16'h0100 - (i * 8);
        end

        #20 rst_n = 1;
        #20;

        n_insts = 0;
        for (i = 0; i < 256; i = i + 1) prog_mem[i] = 32'hFFFFFFFF;
        $readmemh("cru_prog.mem", prog_mem);
        for (i = 0; i < 256; i = i + 1) begin
            if (prog_mem[i] !== 32'hFFFFFFFF) n_insts = i + 1;
        end
        $display("[CRU-PROG] program=%0d instructions loaded", n_insts);
        total_cycles = 0;
        fails = 0;
        for (i = 0; i < n_insts; i = i + 1) begin
            w = prog_mem[i];
            fam = w[1:0];
            sub = w[4:2];
            opA = w[12:5];
            opB = w[20:13];
            opC = w[28:21];
            send_inst;
            wait_done;
            total_cycles = total_cycles + dly;
            if (dly >= 120) begin
                $display("  [FAIL] inst %0d fam=%0d sub=%0d: timeout cyc=%0d", i, fam, sub, dly);
                fails = fails + 1;
                i = n_insts; /* abort */
            end else if (i < 4 || i >= n_insts - 2) begin
                $display("  [inst %0d] fam=%0d sub=%0d done=1 cyc=%0d status=0x%02X result=0x%016X",
                         i, fam, sub, dly, chip_status, chip_result);
            end
        end
        $display("RESULT: n_insts=%0d cycles=%0d fails=%0d status=0x%02X result=0x%016X",
                 n_insts, total_cycles, fails, chip_status, chip_result);
        if (fails == 0)
            $display("[FINAL: PASS] cru_chip program-loadable harness");
        else
            $display("[FINAL: FAIL] cru_chip program-loadable harness");
        $finish;
    end
endmodule