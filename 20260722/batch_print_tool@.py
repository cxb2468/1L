"""
批量打印唛头工具 (GUI整合版)
功能：根据模板Excel文件批量生成带有编号的唛头，并支持通过Excel COM进行高级打印设置
"""

import sys
import os
import gc
import copy
import winreg

from PyQt5.QtWidgets import (QApplication, QMainWindow, QPushButton, QLabel,
                             QLineEdit, QVBoxLayout, QWidget, QFileDialog,
                             QHBoxLayout, QComboBox, QMessageBox)
from PyQt5.QtCore import Qt

import win32print
import win32com.client
from openpyxl import load_workbook, Workbook



# ==================== 核心业务逻辑 ====================

def batch_generate_marks(template_path, output_path, max_num, cell="A3"):
    """
    批量生成唛头（合并到单个Excel文件）
    :param template_path: 模板Excel文件路径
    :param output_path:   输出Excel文件路径
    :param max_num:       编号上限（如24，则生成 NO.1 ~ NO.24）
    :param cell:          需要修改的单元格位置，默认 A3
    """
    wb_template = load_workbook(template_path)
    ws_template = wb_template.active

    wb_output = Workbook()
    wb_output.remove(wb_output.active)

    for i in range(1, max_num + 1):
        # 每次重新加载模板以确保样式和数据完全独立
        wb_temp = load_workbook(template_path)
        ws_temp = wb_temp.active

        mark_value = f"NO.{i}"
        ws_temp[cell] = mark_value
        ws_temp.title = mark_value

        ws_new = wb_output.create_sheet(title=mark_value)

        # 复制列宽与行高
        for col_letter, col_dim in ws_temp.column_dimensions.items():
            ws_new.column_dimensions[col_letter].width = col_dim.width
        for row_num, row_dim in ws_temp.row_dimensions.items():
            ws_new.row_dimensions[row_num].height = row_dim.height

        # 复制合并单元格
        for merged_range in ws_temp.merged_cells.ranges:
            ws_new.merge_cells(str(merged_range))

        # 复制单元格值、样式及打印设置
        for row in ws_temp.iter_rows():
            for cell_obj in row:
                new_cell = ws_new[cell_obj.coordinate]
                new_cell.value = cell_obj.value
                if cell_obj.has_style:
                    new_cell.font = copy.copy(cell_obj.font)
                    new_cell.border = copy.copy(cell_obj.border)
                    new_cell.fill = copy.copy(cell_obj.fill)
                    new_cell.number_format = cell_obj.number_format
                    new_cell.protection = copy.copy(cell_obj.protection)
                    new_cell.alignment = copy.copy(cell_obj.alignment)

        ws_new.sheet_format = copy.copy(ws_temp.sheet_format)
        ws_new.print_options = copy.copy(ws_temp.print_options)
        ws_new.page_margins = copy.copy(ws_temp.page_margins)
        ws_new.page_setup = copy.copy(ws_temp.page_setup)

        wb_temp.close()

    wb_output.save(output_path)
    wb_template.close()


def batch_generate_separate_files(template_path, output_dir, max_num, cell="A3"):
    """
    批量生成唛头（每个唛头生成单独的Excel文件）
    :param template_path: 模板Excel文件路径
    :param output_dir:    输出文件夹路径
    :param max_num:       编号上限
    :param cell:          需要修改的单元格位置
    """
    os.makedirs(output_dir, exist_ok=True)
    for i in range(1, max_num + 1):
        wb = load_workbook(template_path)
        ws = wb.active
        ws[cell] = f"NO.{i}"
        file_path = os.path.join(output_dir, f"唛头_NO.{i}.xlsx")
        wb.save(file_path)
        wb.close()


# ==================== GUI 界面逻辑 ====================

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('批量打印工具')
        self.setGeometry(100, 100, 300, 200)

        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout()

        # 模板选择
        self.template_label = QLabel('未选择模板文件', self)
        self.template_button = QPushButton('选择模板', self)
        self.template_button.clicked.connect(self.select_template)
        template_layout = QHBoxLayout()
        template_layout.addWidget(self.template_label)
        template_layout.addWidget(self.template_button)
        layout.addLayout(template_layout)

        # 批量打印数量
        self.print_count_input = QLineEdit(self)
        self.print_count_input.setPlaceholderText('请输入打印数量')
        self.print_count_input.textChanged.connect(self.validate_print_count)
        layout.addWidget(QLabel('批量打印数量:'))
        layout.addWidget(self.print_count_input)

        # 生成合并文件按钮
        self.generate_button = QPushButton('生成合并后的文件', self)
        self.generate_button.clicked.connect(self.generate_file)
        layout.addWidget(self.generate_button)

        # 打印机选择
        self.printer_label = QLabel('选择打印机:', self)
        self.printer_combo = QComboBox(self)
        self.load_printers()
        layout.addWidget(self.printer_label)
        layout.addWidget(self.printer_combo)

        # 双面打印选项
        self.duplex_label = QLabel('打印方式:', self)
        self.duplex_combo = QComboBox(self)
        self.duplex_combo.addItems(['单面打印', '双面打印'])
        layout.addWidget(self.duplex_label)
        layout.addWidget(self.duplex_combo)

        # 方向选项
        self.orientation_label = QLabel('方向:', self)
        self.orientation_combo = QComboBox(self)
        self.orientation_combo.addItems(['横向', '纵向'])
        layout.addWidget(self.orientation_label)
        layout.addWidget(self.orientation_combo)

        # 生成合并文件并打印按钮
        self.print_button = QPushButton('生成合并文件并打印', self)
        self.print_button.clicked.connect(self.generate_merged_and_print)
        layout.addWidget(self.print_button)

        main_widget.setLayout(layout)

    def select_template(self):
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(
            self, '选择模板文件', '',
            'Excel Files (*.xlsx);;All Files (*)', options=options
        )
        if file_name:
            self.template_label.setText(file_name)

    def validate_print_count(self):
        text = self.print_count_input.text()
        if text == "":
            return
        try:
            value = int(text)
            if value <= 0:
                raise ValueError("必须大于0")
        except ValueError:
            QMessageBox.warning(self, '输入无效', '请输入有效的正整数')
            self.print_count_input.blockSignals(True)
            self.print_count_input.setText("")
            self.print_count_input.blockSignals(False)

    def load_printers(self):
        """从注册表读取Excel COM兼容的完整打印机名称（含端口信息）"""
        printers = []
        default_printer = None
        try:
            default_printer = win32print.GetDefaultPrinter()
        except Exception:
            pass

        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows NT\CurrentVersion\Devices"
            )
            i = 0
            while True:
                try:
                    name, _, _ = winreg.EnumValue(key, i)
                    printers.append(name)
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except Exception:
            for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL):
                printers.append(p[2])

        if default_printer:
            matched = [p for p in printers if default_printer in p]
            if matched:
                printers.remove(matched[0])
                printers.insert(0, matched[0])

        self.printer_combo.clear()
        self.printer_combo.addItems(printers)

    def generate_file(self):
        template_path = self.template_label.text()
        if template_path == '未选择模板文件':
            QMessageBox.warning(self, '未选择模板', '请先选择一个模板文件')
            return
        try:
            max_num = int(self.print_count_input.text())
        except ValueError:
            QMessageBox.warning(self, '数量无效', '请输入有效的打印数量')
            return

        output_file = f'批量唛头_NO1-NO{max_num}.xlsx'
        try:
            batch_generate_marks(template_path, output_file, max_num)
            QMessageBox.information(self, '生成成功', f'文件 {output_file} 已成功生成')
        except Exception as e:
            QMessageBox.critical(self, '生成失败', str(e))

    def generate_merged_and_print(self):
        template_path = self.template_label.text()
        if template_path == '未选择模板文件':
            QMessageBox.warning(self, '未选择模板', '请先选择一个模板文件')
            return

        try:
            max_num = int(self.print_count_input.text())
        except ValueError:
            QMessageBox.warning(self, '数量无效', '请输入有效的打印数量')
            return

        printer_name = self.printer_combo.currentText()
        orientation = self.orientation_combo.currentText()

        output_file = os.path.abspath(f'批量唛头_NO1-NO{max_num}.xlsx')
        try:
            batch_generate_marks(template_path, output_file, max_num)
        except Exception as e:
            QMessageBox.critical(self, '生成失败', str(e))
            return

        excel = None
        wb = None
        try:
            excel = win32com.client.Dispatch("Excel.Application")
            excel.Visible = False
            excel.DisplayAlerts = False

            wb = excel.Workbooks.Open(output_file)

            page_orientation = 2 if orientation == '横向' else 1
            for sheet in wb.Worksheets:
                sheet.PageSetup.Orientation = page_orientation

            wb.PrintOut(None, None, 1, False, printer_name)

            QMessageBox.information(
                self, '完成',
                f'✅ 合并文件已生成:\n{output_file}\n\n'
                f'🖨️ 已发送至打印机:\n{printer_name}\n'
                f'📐 方向: {orientation}'
            )
        except Exception as e:
            QMessageBox.critical(self, '打印失败', f'Excel COM 调用出错:\n{str(e)}')
        finally:
            if wb:
                try:
                    wb.Close(SaveChanges=False)
                except Exception:
                    pass
            if excel:
                try:
                    excel.Quit()
                except Exception:
                    pass
            del wb
            del excel
            gc.collect()


# ==================== 程序入口 ====================

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())